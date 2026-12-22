"""The vault-run command, run as a process against a fake Vault client and fake programs."""

import base64
import json
import os
import pathlib
import pty
import pwd
import signal
import subprocess
import sys
import time
import urllib.parse

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "roles/vault_run/files/vault-run"
PYTHON = os.environ.get("VAULT_RUN_PYTHON", sys.executable)
SECRET = "s3cr3t/value+with=chars"
REFUSED = 125

# The installed command has fixed paths and limits; the tests call main() with their own. Each test
# has its own temporary directory, so parallel runs do not see each other's files.
HARNESS = """
import importlib.machinery, importlib.util, os, sys
loader = importlib.machinery.SourceFileLoader("vault_run", sys.argv[1])
module = importlib.util.module_from_spec(importlib.util.spec_from_loader("vault_run", loader))
sys.dont_write_bytecode = True
loader.exec_module(module)
here = os.path.dirname(sys.argv[2])
base = module.base_environment
module.base_environment = lambda: {**base(), "TMPDIR": os.path.join(here, "tmp")}
module.VAULT_SECONDS = 2
sys.exit(module.main(sys.argv[3:], sys.argv[2], os.getuid()))
"""

FAKE_VAULT = """#!%s -I
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "calls"), "a") as calls:
    calls.write(json.dumps({"argv": sys.argv[1:], "env": dict(os.environ)}) + "\\n")
mode = open(os.path.join(here, "mode")).read()
if mode == "denied":
    sys.exit("Error making API request. Code: 403. Errors: * permission denied")
if mode == "missing":
    print("No value found at kv/data/app", file=sys.stderr)
    sys.exit(2)
if mode == "slow":
    time.sleep(30)
print(json.dumps({"data": {"data": json.load(open(os.path.join(here, "entry")))}}))
"""


class Box:
    def __init__(self, path):
        self.path = path
        self.config = path / "vault-run.json"
        self.vault = path / "vault"
        self.vault.write_text(FAKE_VAULT % PYTHON)
        self.vault.chmod(0o755)
        self.tmp = path / "tmp"
        self.tmp.mkdir()
        self.entry({"token": SECRET, "user": "bob"})
        self.mode("ok")

    def entry(self, data):
        (self.path / "entry").write_text(json.dumps(data))

    def mode(self, value):
        (self.path / "mode").write_text(value)

    def program(self, source, **profile):
        return {
            "command": [PYTHON, "-I", "-c", source],
            "mount": "kv",
            "path": "app",
            "secrets": [{"field": "token", "env": "TOKEN"}],
            **profile,
        }

    def write(self, profile, **top):
        self.config.write_text(
            json.dumps(
                {
                    "vault_address": "https://vault.example",
                    "vault_path": str(self.vault),
                    "profiles": {"app": profile},
                    **top,
                }
            )
        )
        self.config.chmod(0o644)

    def argv(self, *args):
        return [PYTHON, "-I", "-c", HARNESS, str(SCRIPT), str(self.config), *args]

    def run(self, *args, env=None, stdin=None):
        return subprocess.run(
            self.argv(*(args or ("app",))),
            capture_output=True,
            timeout=25,
            input=stdin,
            env={**os.environ, **(env or {})},
            cwd=self.path,
        )

    def calls(self):
        path = self.path / "calls"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


@pytest.fixture(autouse=True)
def interrupts_are_not_ignored():
    # A shell starts background jobs with SIGINT ignored, and the command respects that.
    before = signal.signal(signal.SIGINT, signal.default_int_handler)
    yield
    signal.signal(signal.SIGINT, before)


@pytest.fixture
def box(tmp_path):
    return Box(tmp_path)


def refused(result, *words):
    err = result.stderr.decode()
    assert result.returncode == REFUSED, err
    assert result.stdout == b""
    assert len(err.splitlines()) == 1, err
    assert SECRET not in err
    for word in words:
        assert word in err
    return True


# Profiles and refusals


@pytest.mark.parametrize("args", [(), ("other",), ("--help",)])
def test_unknown_or_missing_profile_is_refused(box, args):
    box.write(box.program("print('started')"))
    result = subprocess.run(box.argv(*args), capture_output=True, timeout=25)
    assert refused(result, "app")
    assert box.calls() == []


def test_arguments_are_refused_by_default(box):
    box.write(box.program("print('started')"))
    assert refused(box.run("app", "extra"), "arguments")
    assert box.calls() == []


def test_arguments_are_passed_when_the_profile_allows_them(box):
    box.write(box.program("import sys; print(sys.argv[1:])", arguments=True))
    assert box.run("app", "a b", "-c").stdout == b"['a b', '-c']\n"


@pytest.mark.parametrize(
    "change",
    [
        {"command": ["relative"]},
        {"command": []},
        {"command": "/bin/echo"},
        {"unknown": 1},
        {"output": "loud"},
        {"arguments": "yes"},
        {"secrets": []},
        {"secrets": [{"field": "token"}]},
        {"secrets": [{"field": "token", "env": "A", "file": "B"}]},
        {"secrets": [{"field": "token", "env": "PATH"}]},
        {"env": {"TOKEN": "x"}},
        {"env": {"N": 1}},
        {"mount": ""},
    ],
)
def test_bad_profile_is_refused(box, change):
    box.write(box.program("print('started')", **change))
    assert refused(box.run(), "app")
    assert box.calls() == []


def test_configuration_others_can_write_is_refused(box):
    box.write(box.program("print('started')"))
    for mode in (0o664, 0o646):
        box.config.chmod(mode)
        assert refused(box.run(), "vault-run.json")


def test_configuration_of_another_owner_is_refused(box):
    box.write(box.program("print('started')"))
    harness = HARNESS.replace("os.getuid()", "os.getuid() + 1")
    argv = [PYTHON, "-I", "-c", harness, str(SCRIPT), str(box.config), "app"]
    assert refused(subprocess.run(argv, capture_output=True, timeout=25), "vault-run.json")


def test_missing_or_invalid_configuration_is_refused(box):
    assert refused(box.run(), "vault-run.json")
    box.config.write_text("{")
    box.config.chmod(0o644)
    assert refused(box.run(), "vault-run.json")


# Vault and delivery


def test_vault_errors_are_refused_with_the_reason(box):
    box.write(box.program("print('started')"))
    box.mode("denied")
    assert refused(box.run(), "vault login")
    box.mode("missing")
    assert refused(box.run(), "kv", "app")
    box.mode("ok")
    box.entry({"other": "x"})
    assert refused(box.run(), "token")
    box.entry({"token": ""})
    assert refused(box.run(), "token")


def test_slow_vault_is_given_up(box):
    box.write(box.program("print('started')"))
    box.mode("slow")
    start = time.monotonic()
    assert refused(box.run(), "2 seconds")
    assert time.monotonic() - start < 10


def test_installed_limits():
    source = SCRIPT.read_text(encoding="utf-8").replace("'", '"')
    assert source.startswith("#!/usr/bin/python3 -I\n")
    assert "\nVAULT_SECONDS = 15\n" in source
    assert '\nCONFIG = "/usr/local/etc/vault-run.json"\n' in source
    assert "def main(argv, config_path=CONFIG, owner=0):" in source
    code = SCRIPT.read_text(encoding="utf-8").replace("if __name__ ==", "if False and __name__ ==")
    probe = "import os; d = base_environment()['TMPDIR']; print(os.path.isdir(d))"
    out = subprocess.run([PYTHON, "-I", "-c", code + "\n" + probe], capture_output=True, timeout=25)
    assert out.stdout == b"True\n", out.stderr


def test_environment_is_clean_and_the_caller_cannot_redirect_anything(box):
    # /usr/bin/env, because Apple's python3 launcher adds variables of its own.
    box.write(box.program("", command=["/usr/bin/env"], env={"URL": "https://app.example"}))
    hostile = {"VAULT_ADDR": "https://evil", "UV_INDEX_URL": "https://evil", "HOME": "/evil"}
    result = box.run(env={**hostile, "PATH": "/evil"})
    assert result.returncode == 0, result.stderr
    seen = dict(line.split("=", 1) for line in result.stdout.decode().splitlines())
    seen.pop("__CF_USER_TEXT_ENCODING", None)
    assert set(seen) == {"HOME", "USER", "LOGNAME", "LANG", "TMPDIR", "PATH", "TOKEN", "URL"}
    assert seen["URL"] == "https://app.example"
    assert seen["TOKEN"] == "[masked]"
    assert "/evil" not in json.dumps(seen)
    call = box.calls()[0]
    assert call["argv"] == ["kv", "get", "-format=json", "-mount=kv", "app"]
    assert call["env"]["VAULT_ADDR"] == "https://vault.example"
    assert "/evil" not in json.dumps(call["env"])


def test_directory_is_the_home_unless_it_is_set(box):
    box.write(box.program("", command=["/bin/pwd"]))
    home = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
    assert os.path.realpath(box.run().stdout.decode().strip()) == home
    box.write(box.program("", command=["/bin/pwd"], directory="/"))
    assert box.run().stdout == b"/\n"


def test_secret_reaches_the_program_by_environment(box):
    box.write(box.program(f"import os; print(os.environ['TOKEN'] == {SECRET!r})"))
    assert box.run().stdout == b"True\n"


FILE_PROBE = """
import os, stat, sys
path = os.environ["TOKEN_FILE"]
print(open(path).read() == %r, oct(stat.S_IMODE(os.stat(path).st_mode)),
      oct(stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode)), sys.argv[1] == path)
print(path)
""" % SECRET


def test_secret_reaches_the_program_by_file_which_is_removed(box):
    profile = box.program(FILE_PROBE, secrets=[{"field": "token", "file": "TOKEN_FILE"}])
    profile["command"].append("{TOKEN_FILE}")
    box.write(profile)
    first, path = box.run().stdout.decode().splitlines()
    assert first == "True 0o600 0o700 True"
    assert not os.path.exists(os.path.dirname(path))


# Output and process handling


def test_every_form_of_the_secret_is_masked(box):
    pair = base64.b64encode(b"bob:" + SECRET.encode()).decode()
    forms = [
        SECRET,
        base64.b64encode(SECRET.encode()).decode(),
        base64.urlsafe_b64encode(SECRET.encode()).decode(),
        urllib.parse.quote(SECRET, safe=""),
        urllib.parse.quote(SECRET),
        pair,
    ]
    source = (
        "import base64, os, sys, urllib.parse as u; s = os.environ['TOKEN']; b = s.encode()\n"
        "for t in (s, base64.b64encode(b).decode(), base64.urlsafe_b64encode(b).decode(),"
        " u.quote(s, safe=''), u.quote(s), base64.b64encode(b'bob:' + b).decode()):\n"
        "    print('<', t, '>'); print('<', t, '>', file=sys.stderr)\n"
    )
    box.write(box.program(source))
    result = box.run()
    for stream in (result.stdout.decode(), result.stderr.decode()):
        assert stream.count("[masked]") == 6
        assert stream.count(" >") == 6
        for form in forms:
            assert form not in stream
            assert form[8:20] not in stream


def test_secret_split_across_writes_and_at_the_end_is_masked(box):
    source = (
        "import os, sys, time; s = os.environ['TOKEN']\n"
        "for part in ('a ', s[:5], s[5:11], s[11:], ' b ', s):\n"
        "    sys.stdout.write(part); sys.stdout.flush(); time.sleep(0.05)\n"
    )
    box.write(box.program(source))
    assert box.run().stdout == b"a [masked] b [masked]"


def test_overlapping_secrets_leave_no_rest(box):
    box.entry({"short": "abcdefgh", "long": "abcdefghSECRETREST"})
    box.write(
        box.program(
            "import os, sys, time; sys.stdout.write(os.environ['L'][:8]); sys.stdout.flush();"
            "time.sleep(0.1); sys.stdout.write(os.environ['L'][8:] + ' ' + os.environ['S'])",
            secrets=[{"field": "short", "env": "S"}, {"field": "long", "env": "L"}],
        )
    )
    assert box.run().stdout == b"[masked] [masked]"


def test_binary_output_and_a_start_of_the_secret_are_kept(box):
    source = (
        "import os; os.write(1, bytes(range(256)) * 2000 + os.environ['TOKEN'][:6].encode())"
    )
    box.write(box.program(source))
    assert box.run().stdout == bytes(range(256)) * 2000 + SECRET[:6].encode()


def test_unrelated_output_is_not_delayed(box):
    box.write(box.program("import time; print('ready', flush=True); time.sleep(3)"))
    start = time.monotonic()
    with subprocess.Popen(box.argv("app"), stdout=subprocess.PIPE) as process:
        assert process.stdout.readline() == b"ready\n"
        assert time.monotonic() - start < 2.5
        process.terminate()


def test_short_secret_is_refused_unless_it_is_not_secret(box):
    secrets = [{"field": "token", "env": "TOKEN"}, {"field": "user", "env": "NAME"}]
    source = "import os; print(os.environ['NAME'])"
    box.write(box.program(source, secrets=secrets))
    assert refused(box.run(), "user", "8 characters")
    secrets[1]["mask"] = False
    box.write(box.program(source, secrets=secrets))
    assert box.run().stdout == b"bob\n"


def test_pass_mode_is_an_unchanged_two_way_exchange(box):
    source = (
        "import os, sys\n"
        "for line in sys.stdin:\n"
        "    print(line.strip()[::-1], os.environ['TOKEN'], flush=True)\n"
    )
    box.write(box.program(source, output="pass"))
    with subprocess.Popen(
        box.argv("app"), stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as process:
        for word in (b"abc", b"def"):
            process.stdin.write(word + b"\n")
            process.stdin.flush()
            assert process.stdout.readline() == word[::-1] + b" " + SECRET.encode() + b"\n"
        process.stdin.close()
        assert process.wait(10) == 0


def test_stdin_reaches_the_program_in_mask_mode(box):
    box.write(box.program("import sys; print(sys.stdin.read().upper())"))
    assert box.run(stdin=b"text").stdout == b"TEXT\n"


@pytest.mark.parametrize("output", ["mask", "pass"])
def test_exit_code_is_returned(box, output):
    box.write(box.program("raise SystemExit(7)", output=output))
    assert box.run().returncode == 7
    box.write(box.program("import os; os.kill(os.getpid(), 9)", output=output))
    assert box.run().returncode == 128 + 9


@pytest.mark.parametrize("output", ["mask", "pass"])
def test_signal_reaches_the_program_and_files_are_removed(box, output):
    source = (
        "import os, signal, sys, time\n"
        "signal.signal(signal.SIGTERM, lambda *a: (print('stopped', flush=True), sys.exit(3)))\n"
        "print(os.environ['TOKEN_FILE'], flush=True); time.sleep(20)\n"
    )
    box.write(
        box.program(source, output=output, secrets=[{"field": "token", "file": "TOKEN_FILE"}])
    )
    with subprocess.Popen(box.argv("app"), stdout=subprocess.PIPE) as process:
        path = process.stdout.readline().decode().strip()
        assert os.path.exists(path)
        process.send_signal(signal.SIGTERM)
        assert process.stdout.read() == b"stopped\n"
        assert process.wait(10) == 3
    assert not os.path.exists(os.path.dirname(path))


def test_program_that_cannot_start_is_refused_and_files_are_removed(box):
    box.write(
        box.program("", secrets=[{"field": "token", "file": "F"}], command=["/nonexistent/program"])
    )
    assert refused(box.run(), "/nonexistent/program")
    assert os.listdir(box.tmp) == []


def test_signal_before_the_program_starts_removes_files(box):
    # The signal arrives while the secrets are being written.
    harness = HARNESS.replace(
        "module.VAULT_SECONDS = 2",
        "deliver = module.deliver\n"
        "def slow(*args):\n"
        "    deliver(*args); print('written', flush=True); import time; time.sleep(20)\n"
        "module.deliver = slow",
    )
    box.write(
        box.program("print('started')", secrets=[{"field": "token", "file": "TOKEN_FILE"}])
    )
    argv = [PYTHON, "-I", "-c", harness, str(SCRIPT), str(box.config), "app"]
    with subprocess.Popen(argv, stdout=subprocess.PIPE) as process:
        assert process.stdout.readline() == b"written\n"
        assert len(os.listdir(box.tmp)) == 1
        process.send_signal(signal.SIGTERM)
        assert process.stdout.read() == b""
        assert process.wait(10) == 128 + signal.SIGTERM
    assert os.listdir(box.tmp) == []


# Findings of the review


KEY = (
    "-----BEGIN FAKE KEY-----\n"
    + "\n".join(base64.b64encode(bytes([n]) * 48).decode() for n in (1, 2, 3))
    + "\n-----END FAKE KEY-----\n"
)


@pytest.mark.parametrize("value", [SECRET + "\n", f"  {SECRET} ", SECRET + "\r\n"])
def test_value_is_masked_when_the_program_trims_it(box, value):
    box.entry({"token": value})
    box.write(box.program("import os; print(os.environ['TOKEN'].strip() + '.')"))
    assert box.run().stdout == b"[masked].\n"


@pytest.mark.parametrize("change", ["t.strip()", "t.replace(chr(10), chr(13) + chr(10))"])
@pytest.mark.parametrize("prefix", ["", "    ", "key: | "])
def test_lines_of_a_key_are_masked(box, change, prefix):
    box.entry({"token": KEY})
    source = f"import os; t = os.environ['TOKEN']; t = {change}\n"
    source += f"print('\\n'.join({prefix!r} + line for line in t.split('\\n')))"
    box.write(box.program(source))
    out = box.run().stdout.decode()
    assert "[masked]" in out
    for line in KEY.splitlines()[1:-1]:
        assert line not in out


def test_escapes_of_other_json_and_url_writers_are_masked(box):
    value = 'p<a>&/"q\u00e4zz9'
    box.entry({"token": value})
    texts = [
        r"p\u003ca\u003e\u0026/\"q" + "\u00e4zz9",
        r"p<a>&\/\"q\u00e4zz9",
        r"p<a>&/\"q\u00E4zz9",
        r"p<a>&/\"q" + "\u00e4zz9",
        "p%3ca%3e%26%2f%22q%c3%a4zz9",
    ]
    source = f"import os\nfor t in {texts!r}: os.write(1, (t + chr(10)).encode())"
    box.write(box.program(source))
    assert box.run().stdout == b"[masked]\n" * len(texts)


def test_secrets_that_overlap_in_the_output_are_masked_together(box):
    box.entry({"one": "abcdefgh", "two": "efghijkl"})
    source = (
        "import sys, time\n"
        "for part in ('abcdefghijkl ', 'abcd', 'efgh', 'ijkl'):\n"
        "    sys.stdout.write(part); sys.stdout.flush(); time.sleep(0.05)"
    )
    secrets = [{"field": "one", "env": "ONE"}, {"field": "two", "env": "TWO"}]
    box.write(box.program(source, secrets=secrets))
    assert box.run().stdout == b"[masked] [masked]"


COUNT_INTERRUPTS = """
import signal, sys, time
count = []
signal.signal(signal.SIGINT, lambda *a: count.append(1))
print("ready", flush=True)
end = time.monotonic() + 1.5
while time.monotonic() < end:
    time.sleep(0.05)
print("interrupts", len(count), flush=True)
"""


@pytest.mark.parametrize("output", ["mask", "pass"])
def test_interrupt_from_the_terminal_arrives_once(box, output):
    box.write(box.program(COUNT_INTERRUPTS, output=output))
    argv = box.argv("app")
    pid, terminal = pty.fork()
    if pid == 0:
        os.execv(argv[0], argv)
    seen = b""
    try:
        while b"interrupts" not in seen or not seen.endswith(b"\n"):
            seen += os.read(terminal, 1024)
            if seen.endswith(b"ready\r\n"):
                os.write(terminal, b"\x03")
    except OSError:
        pass
    os.waitpid(pid, 0)
    os.close(terminal)
    assert b"interrupts 1" in seen


def test_interrupt_sent_to_the_command_alone_is_forwarded(box):
    box.write(box.program(COUNT_INTERRUPTS))
    with subprocess.Popen(
        box.argv("app"), stdout=subprocess.PIPE, start_new_session=True
    ) as process:
        assert process.stdout.readline() == b"ready\n"
        process.send_signal(signal.SIGINT)
        assert process.stdout.read() == b"interrupts 1\n"


def test_background_child_that_keeps_the_output_does_not_hold_the_command(box):
    source = (
        "import subprocess\n"
        "print('done', flush=True)\n"
        "subprocess.Popen(['/bin/sleep', '15'])\n"
    )
    secrets = [{"field": "token", "file": "TOKEN_FILE"}]
    box.write(box.program(source, secrets=secrets))
    start = time.monotonic()
    result = box.run()
    assert (result.returncode, result.stdout) == (0, b"done\n")
    assert time.monotonic() - start < 8
    assert os.listdir(box.tmp) == []


def test_slow_reader_gets_everything(box):
    box.write(box.program("import sys; sys.stdout.write('x' * 1000000)"))
    with subprocess.Popen(box.argv("app"), stdout=subprocess.PIPE) as process:
        time.sleep(3)
        assert len(process.stdout.read()) == 1000000
        assert process.wait(10) == 0


def test_output_that_does_not_block_is_complete(box):
    box.write(box.program("import sys; sys.stdout.write('x' * 1000000)"))
    reader, writer = os.pipe()
    os.set_blocking(writer, False)
    with subprocess.Popen(box.argv("app"), stdout=writer) as process:
        os.close(writer)
        time.sleep(1)
        with open(reader, "rb") as file:
            assert len(file.read()) == 1000000
        assert process.wait(10) == 0


def test_signal_while_the_program_starts_is_delivered_to_it(box):
    harness = HARNESS.replace(
        "module.VAULT_SECONDS = 2",
        "import signal\n"
        "popen = module.subprocess.Popen\n"
        "class Popen(popen):\n"
        "    def __init__(self, command, **kwargs):\n"
        "        super().__init__(command, **kwargs)\n"
        "        if 'kv' not in command: os.kill(os.getpid(), signal.SIGTERM)\n"
        "module.subprocess.Popen = Popen",
    )
    survived = box.path / "survived"
    box.write(box.program(f"import time; time.sleep(2); open({str(survived)!r}, 'w')"))
    argv = [PYTHON, "-I", "-c", harness, str(SCRIPT), str(box.config), "app"]
    start = time.monotonic()
    result = subprocess.run(argv, capture_output=True, timeout=25)
    assert result.returncode == 128 + signal.SIGTERM, result.stderr
    assert time.monotonic() - start < 10
    time.sleep(2.5)
    assert not survived.exists()


def test_interrupt_during_the_vault_call_is_quiet(box):
    box.write(box.program("print('started')"))
    box.mode("slow")
    with subprocess.Popen(
        box.argv("app"), stdout=subprocess.PIPE, stderr=subprocess.PIPE
    ) as process:
        while not box.calls():
            time.sleep(0.05)
        process.send_signal(signal.SIGINT)
        out, err = process.communicate(timeout=10)
        assert (process.returncode, out, err) == (128 + signal.SIGINT, b"", b"")


def test_unexpected_problems_are_one_line_without_values(box):
    (box.path / "entry").write_text('{"token": "abcdefgh\\ud800xyz"}')
    box.write(box.program("print('started')"))
    result = box.run()
    assert refused(result, "token")
    assert b"abcdefgh" not in result.stderr
    box.entry({"token": SECRET})
    box.write(box.program("print('started')", directory=5))
    assert refused(box.run(), "directory")
    box.write(box.program("print('started')", directory="/nonexistent"))
    assert refused(box.run(), "directory", "/nonexistent")
    box.tmp.rmdir()
    box.write(box.program("print('started')"))
    assert refused(box.run())


def test_ignored_hangup_stays_ignored(box):
    source = "import signal; print(signal.getsignal(signal.SIGHUP) == signal.SIG_IGN)"
    box.write(box.program(source))
    result = subprocess.run(
        ["/usr/bin/nohup", *box.argv("app")],
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=25,
    )
    assert result.stdout == b"True\n"


def test_check_validates_every_profile_of_a_file(box):
    box.write(box.program("print('started')"))
    assert box.run("--check", str(box.config)).returncode == 0
    box.write(box.program("print('started')", directory="relative"))
    assert refused(box.run("--check", str(box.config)), "app", "directory")
    box.write(box.program("print('started')"), vault_address="")
    assert refused(box.run("--check", str(box.config)), "vault_address")
    assert box.calls() == []
