"""The settings task, rendered with Ansible's own templating against a file Claude Code wrote."""

import base64
import json
import pathlib

import yaml
from ansible import template as ansible_template
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar

# ansible-core < 2.19 templates every string; only 2.19+ needs strings marked as trusted.
trust_as_template = getattr(ansible_template, "trust_as_template", lambda value: value)

ROLE = pathlib.Path(__file__).resolve().parents[2] / "roles/claude"
TASKS = yaml.safe_load((ROLE / "tasks/config.yml").read_text(encoding="utf-8"))

PERMISSIONS_CLAUDE_ORDER = {
    "allow": ["Read"],
    "deny": ["Bash(terraform apply *)"],
    "ask": ["Bash(git push *)"],
}
PERMISSIONS_MANAGED_ORDER = {
    "allow": ["Read"],
    "ask": ["Bash(git push *)"],
    "deny": ["Bash(terraform apply *)"],
}


def _find(tasks, needle):
    for task in tasks:
        if needle in task.get("name", ""):
            return task
        found = _find(task.get("block", []), needle) if "block" in task else None
        if found:
            return found
    return None


def _trust(value):
    if isinstance(value, str):
        return trust_as_template(value)
    if isinstance(value, list):
        return [_trust(v) for v in value]
    if isinstance(value, dict):
        return {k: _trust(v) for k, v in value.items()}
    return value


def _claude_writes(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _run(live, managed, policy=None, path="/tmp/claude/settings.json", policy_paths=None):
    """Return the text the task leaves in one target file, or None when it does not write."""
    task = _find(TASKS, "create settings")
    current = {}
    if live is not None:
        current["content"] = base64.b64encode(live.encode()).decode()
    variables = {
        "item": {"item": path, "stat": {"exists": live is not None}},
        "claude_settings_index": 0,
        "claude_settings_current": {"results": [current]},
        "claude_settings": managed,
        "claude_policy": policy or {},
        "claude_policy_paths": policy_paths or ["/tmp/claude/settings.json"],
        "claude_config_path": "/tmp/claude",
        "claude_user_name": "user",
        "claude_user_group": "staff",
    }
    variables.update(_trust(_find(TASKS, "config | settings").get("vars", {})))
    variables.update(_trust(task.get("vars", {})))
    templar = Templar(loader=DataLoader(), variables=variables)
    whens = task.get("when", [])
    whens = [whens] if isinstance(whens, str) else whens
    if not all(templar.template(trust_as_template("{{ (%s) | bool }}" % w)) for w in whens):
        return None
    return templar.template(trust_as_template(task["ansible.builtin.copy"]["content"]))


def _changes(live, managed, *args, **kwargs):
    written = _run(live, managed, *args, **kwargs)
    return written is not None and written != live


def test_unicode_written_by_claude_is_not_a_change():
    live = _claude_writes({"autoMode": {"environment": ["branch → commit — MR"]}, "model": "opus"})
    assert not _changes(live, {"model": "opus"})


def test_key_order_written_by_claude_is_not_a_change():
    live = _claude_writes({"permissions": PERMISSIONS_CLAUDE_ORDER})
    assert not _changes(live, {"permissions": PERMISSIONS_MANAGED_ORDER})


def test_missing_managed_key_is_written_and_unicode_kept():
    live = _claude_writes({"autoMode": {"environment": ["branch → commit"]}})
    written = _run(live, {"model": "opus[1m]"})
    assert written is not None
    data = json.loads(written)
    assert data["model"] == "opus[1m]"
    assert "branch → commit" in written


def test_missing_file_is_created_from_managed_keys():
    written = _run(None, {"model": "opus[1m]"})
    assert json.loads(written) == {"model": "opus[1m]"}
