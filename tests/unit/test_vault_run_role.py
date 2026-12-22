"""The vault_run role: checks and rendered profiles, with Ansible's own templating."""

import importlib.machinery
import importlib.util
import json
import pathlib
import sys

import yaml
from test_claude_settings_idempotence import DataLoader, Templar, _find, _trust

ROOT = pathlib.Path(__file__).resolve().parents[2]
ROLE = ROOT / "roles/vault_run"


def _load(name):
    return yaml.safe_load((ROLE / name).read_text(encoding="utf-8"))


CHECK = _load("tasks/check.yml")
CONFIG = _load("tasks/config.yml")
MOLECULE = yaml.safe_load(
    (ROOT / "extensions/molecule/vault_run/vars/main.yml").read_text(encoding="utf-8")
)


def _template(text, **variables):
    return Templar(loader=DataLoader(), variables=variables).template(_trust(text))


def _passes(task, **variables):
    that = _find(CHECK, task)["ansible.builtin.assert"]["that"]
    return all(_template("{{ (%s) | bool }}" % condition, **variables) for condition in that)


def test_role_is_opt_in():
    assert _load("defaults/main.yml")["vault_run_profiles"] == {}
    for task in _load("tasks/main.yml"):
        assert task["when"] == ["vault_run_profiles | length > 0"]


def test_vault_settings_are_checked():
    good = {
        "vault_run_address": "https://vault.example",
        "vault_run_client_path": "/opt/homebrew/bin/vault",
    }
    assert _passes("vault settings", **good)
    assert not _passes("vault settings", **{**good, "vault_run_address": ""})
    assert not _passes("vault settings", **{**good, "vault_run_client_path": "vault"})


def test_profiles_are_checked():
    good = MOLECULE["vault_run_profiles"]["masked"]
    assert _passes("check | profiles", item={"key": "app", "value": good})
    for key in ("command", "mount", "path", "secrets"):
        bad = {k: v for k, v in good.items() if k != key}
        assert not _passes("check | profiles", item={"key": "app", "value": bad}), key
    assert not _passes(
        "check | profiles", item={"key": "app", "value": {**good, "command": ["env"]}}
    )


def test_directories_that_a_session_could_write_are_refused():
    root = {"exists": True, "uid": 0, "wgrp": False, "woth": False}
    assert _passes("belong to root", item={"stat": root})
    for change in ({"uid": 501}, {"wgrp": True}, {"woth": True}):
        assert not _passes("belong to root", item={"stat": {**root, **change}})


def test_installed_files_belong_to_root():
    for name, module, mode in (
        ("create command", "ansible.builtin.copy", "0755"),
        ("create profiles", "ansible.builtin.template", "0644"),
        ("create directories", "ansible.builtin.file", "0755"),
    ):
        task = _find(CONFIG, name)
        assert task["become"] is True
        assert (task[module]["owner"], task[module]["mode"]) == ("root", mode)


def test_profiles_are_validated_by_the_command_before_they_are_installed():
    names = [task["name"] for task in CONFIG]
    assert names.index("config | create command") < names.index("config | create profiles")
    task = _find(CONFIG, "create profiles")["ansible.builtin.template"]
    assert task["validate"] == "/usr/local/bin/vault-run --check %s"


def test_directory_checks_follow_symlinks():
    assert _find(CHECK, "check | installation directories")["ansible.builtin.stat"]["follow"] is True


def test_command_accepts_the_rendered_profiles(tmp_path):
    text = (ROLE / "templates/vault-run.json.j2").read_text(encoding="utf-8")
    config = _template(
        text,
        # Trusted, as Ansible treats a vars file: `{#` and the like in a value are Jinja syntax.
        **{**_trust(MOLECULE), "ansible_facts": {"user_dir": "/Users/me"}},
    )
    config = json.loads(config) if isinstance(config, str) else config
    sys.dont_write_bytecode = True
    loader = importlib.machinery.SourceFileLoader("vault_run", str(ROLE / "files/vault-run"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("vault_run", loader))
    loader.exec_module(module)
    assert set(config["profiles"]) == {"masked", "passed"}
    for name, profile in config["profiles"].items():
        module.check_profile(name, profile)
