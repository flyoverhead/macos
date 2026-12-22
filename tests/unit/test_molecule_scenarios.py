"""The script that selects molecule jobs, run in a small git repository."""

import json
import pathlib
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".github/scripts/molecule-scenarios.sh"
CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
GALAXY = "namespace: acme\nname: tools\nversion: 1.0.0\ndependencies: {}\n"
BOTH = {"macos-15", "macos-26"}


class Repo:
    def __init__(self, path):
        self.path = path
        self.git("init", "-q", "-b", "main")
        self.write("galaxy.yml", GALAXY)
        for name in ("alpha", "beta"):
            self.write(f"roles/{name}/tasks/main.yml", "---\n")
            self.write(f"extensions/molecule/{name}/molecule.yml", "---\n")
            self.write(f"extensions/molecule/{name}/converge.yml", f"- role: acme.tools.{name}\n")
        self.base = self.commit()

    def git(self, *args):
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        options = [*identity, "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
        result = subprocess.run(
            ["git", *options, *args], cwd=self.path, check=True, capture_output=True, text=True
        )
        return result.stdout.strip()

    def write(self, name, text):
        path = self.path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "change")
        return self.git("rev-parse", "HEAD")

    def jobs(self, *args):
        result = subprocess.run(
            ["bash", str(SCRIPT), *args], cwd=self.path, capture_output=True, text=True
        )
        assert result.returncode == 0, result.stderr
        found = {}
        for pair in json.loads(result.stdout):
            found.setdefault(pair["scenario"], set()).add(pair["distro"])
        return found


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path)


def test_pull_request_tests_the_changed_role_on_the_newest_macos(repo):
    repo.write("roles/alpha/tasks/main.yml", "--- # changed\n")
    repo.commit()
    assert repo.jobs("pull_request", repo.base) == {"alpha": {"macos-26"}}


def test_push_tests_the_changed_role_on_both(repo):
    repo.write("roles/alpha/tasks/main.yml", "--- # changed\n")
    repo.commit()
    assert repo.jobs("push", repo.base) == {"alpha": BOTH}


@pytest.mark.parametrize("event", ["schedule", "workflow_dispatch"])
def test_other_events_test_everything_on_both(repo, event):
    assert repo.jobs(event, "") == {"alpha": BOTH, "beta": BOTH}


def test_version_change_alone_needs_no_job(repo):
    repo.write("galaxy.yml", GALAXY.replace("1.0.0", "1.1.0"))
    repo.write("CHANGELOG.md", "text\n")
    repo.commit()
    assert repo.jobs("pull_request", repo.base) == {}
    assert repo.jobs("push", repo.base) == {}


def test_version_change_with_a_role_needs_only_that_role(repo):
    repo.write("galaxy.yml", GALAXY.replace("1.0.0", "1.1.0"))
    repo.write("roles/beta/defaults/main.yml", "---\n")
    repo.commit()
    assert repo.jobs("pull_request", repo.base) == {"beta": {"macos-26"}}


@pytest.mark.parametrize(
    "text",
    [
        GALAXY.replace("1.0.0", "1.1.0").replace("{}", "{community.general: '>=1.0.0'}"),
        GALAXY.replace("name: tools", "name: other"),
        GALAXY + "build_ignore: [docs]\n",
    ],
)
def test_other_galaxy_changes_test_everything(repo, text):
    repo.write("galaxy.yml", text)
    repo.commit()
    assert set(repo.jobs("pull_request", repo.base)) == {"alpha", "beta"}


@pytest.mark.parametrize(
    "name",
    [
        "extensions/molecule/config.yml",
        "extensions/molecule/utils/playbooks/guard.yml",
        "requirements.yml",
        ".github/workflows/ci.yml",
        ".github/scripts/molecule-scenarios.sh",
    ],
)
def test_shared_files_test_everything(repo, name):
    repo.write(name, "changed\n")
    repo.commit()
    assert repo.jobs("pull_request", repo.base) == {"alpha": {"macos-26"}, "beta": {"macos-26"}}


def test_role_used_by_another_scenario_selects_both(repo):
    repo.write("extensions/molecule/beta/converge.yml", "- role: acme.tools.alpha\n")
    base = repo.commit()
    repo.write("roles/alpha/tasks/main.yml", "--- # changed\n")
    repo.commit()
    assert set(repo.jobs("pull_request", base)) == {"alpha", "beta"}


@pytest.mark.parametrize("base", ["0" * 40, "f" * 40, ""])
def test_push_with_an_unknown_base_tests_everything(repo, base):
    assert repo.jobs("push", base) == {"alpha": BOTH, "beta": BOTH}


def test_pull_request_without_a_base_is_an_error(repo):
    result = subprocess.run(["bash", str(SCRIPT), "pull_request"], cwd=repo.path, capture_output=True)
    assert result.returncode != 0


def test_a_merge_does_not_cancel_the_run_of_the_merge_before():
    assert "github.event_name == 'push' && github.sha || github.ref" in CI
    assert "github.event.pull_request.base.sha || github.event.before" in CI
