"""One policy merged into several settings.json files, rendered with Ansible's own templating."""

import json
import pathlib

import yaml
from test_claude_settings_idempotence import (
    TASKS,
    DataLoader,
    Templar,
    _changes,
    _claude_writes,
    _find,
    _run,
    _trust,
)

ROLE = pathlib.Path(__file__).resolve().parents[2] / "roles/claude"
DEFAULTS = yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8"))
MAIN = yaml.safe_load((ROLE / "tasks/main.yml").read_text(encoding="utf-8"))

OWN = "/tmp/claude/settings.json"
OTHER = "/tmp/other/settings.json"
BOTH = {"policy_paths": [OWN, OTHER]}
POLICY = {
    "permissions": {"deny": ["Read(~/.shared)", "Read(~/.policy)"], "ask": ["Bash(git push *)"]},
    "cleanupPeriodDays": 14,
}


def _targets(settings, policy, policy_paths):
    variables = {
        "claude_settings": settings,
        "claude_policy": policy,
        "claude_policy_paths": policy_paths,
        "claude_config_path": "/tmp/claude",
    }
    variables.update(_trust(_find(TASKS, "config | settings")["vars"]))
    return Templar(loader=DataLoader(), variables=variables).template(
        _trust("{{ claude_settings_paths }}")
    )


def test_policy_is_opt_in_and_targets_the_role_file():
    assert DEFAULTS["claude_policy"] == {}
    assert DEFAULTS["claude_policy_paths"] == ["{{ claude_config_path }}/settings.json"]
    assert _targets({}, {}, [OWN, OTHER]) == []
    assert _targets({"model": "opus"}, {}, [OWN, OTHER]) == [OWN]


def test_targets_are_the_role_file_and_the_policy_files_once_each():
    assert _targets({"model": "opus"}, POLICY, [OWN, OTHER]) == [OWN, OTHER]
    assert _targets({}, POLICY, [OTHER]) == [OTHER]
    assert _targets({"model": "opus"}, POLICY, [OTHER]) == [OWN, OTHER]


def test_config_runs_when_only_a_policy_is_set():
    when = _find(MAIN, "config")["when"]
    assert "claude_policy | length > 0" in when


def test_policy_lists_are_added_to_the_lists_of_the_file():
    live = _claude_writes(
        {
            "model": "haiku",
            "permissions": {"allow": ["Read"], "deny": ["Read(~/.own)", "Read(~/.shared)"]},
        }
    )
    data = json.loads(_run(live, {}, POLICY, OTHER, **BOTH))
    assert data["model"] == "haiku"
    assert data["cleanupPeriodDays"] == 14
    assert data["permissions"]["allow"] == ["Read"]
    assert data["permissions"]["ask"] == ["Bash(git push *)"]
    assert data["permissions"]["deny"] == ["Read(~/.shared)", "Read(~/.policy)", "Read(~/.own)"]


def test_second_run_changes_nothing():
    for path in (OWN, OTHER):
        managed = {"model": "opus", "permissions": {"deny": ["Read(~/.managed)"]}}
        first = _run(_claude_writes({"theme": "dark"}), managed, POLICY, path, **BOTH)
        assert first is not None
        assert not _changes(first, managed, POLICY, path, **BOTH)


def test_rule_appended_by_claude_is_not_a_change():
    data = json.loads(_run(None, {}, POLICY, OTHER, **BOTH))
    data["permissions"]["deny"].append("Read(~/.approved-in-session)")
    assert not _changes(_claude_writes(data), {}, POLICY, OTHER, **BOTH)


def test_managed_lists_still_replace_and_the_policy_goes_on_top():
    live = _claude_writes({"permissions": {"deny": ["Read(~/.stale)"]}})
    managed = {"permissions": {"deny": ["Read(~/.managed)"]}}
    data = json.loads(_run(live, managed, POLICY, OWN, **BOTH))
    assert data["permissions"]["deny"] == [
        "Read(~/.shared)",
        "Read(~/.policy)",
        "Read(~/.managed)",
    ]


def test_policy_wins_over_managed_scalars():
    data = json.loads(_run(None, {"cleanupPeriodDays": 90}, POLICY, OWN, **BOTH))
    assert data["cleanupPeriodDays"] == 14


def test_managed_settings_stay_out_of_other_files():
    data = json.loads(_run(None, {"model": "opus"}, POLICY, OTHER, **BOTH))
    assert "model" not in data


def test_policy_skips_the_role_file_when_it_is_not_listed():
    data = json.loads(_run(None, {"model": "opus"}, POLICY, OWN, policy_paths=[OTHER]))
    assert data == {"model": "opus"}


def test_missing_file_is_created_from_the_policy():
    assert json.loads(_run(None, {}, POLICY, OTHER, **BOTH)) == POLICY


def test_spellings_of_one_file_are_one_target_and_get_the_policy():
    for spelling in ("/tmp/claude//settings.json", "/tmp/claude/./settings.json"):
        assert _targets({"model": "opus"}, POLICY, [spelling]) == [OWN]
        data = json.loads(_run(None, {"model": "opus"}, POLICY, OWN, policy_paths=[spelling]))
        assert data == {"model": "opus", **POLICY}


def _accepted(path, home="/Users/me"):
    task = _find(TASKS, "check policy paths")
    templar = Templar(
        loader=DataLoader(), variables={"item": path, "claude_user_home": home}
    )
    return all(
        templar.template(_trust("{{ (%s) | bool }}" % that))
        for that in task["ansible.builtin.assert"]["that"]
    )


def test_policy_paths_must_be_absolute_and_inside_the_home():
    assert _accepted("/Users/me/.claude/settings.json")
    for path in (
        "~/.claude/settings.json",
        ".claude/settings.json",
        "/Library/Application Support/ClaudeCode/managed-settings.json",
        "/Users/me/../other/.claude/settings.json",
        "/Users/meow/.claude/settings.json",
        "/Users/me/settings.json",
    ):
        assert not _accepted(path), path


def test_policy_paths_are_checked_before_anything_is_changed():
    names = [task["name"] for task in TASKS]
    assert names.index("config | check policy paths") == 0


def test_symlinked_settings_file_is_refused_when_a_policy_is_set():
    task = _find(TASKS, "refuse symlinked settings")
    assert task["ansible.builtin.assert"]["that"] == ["not item.stat.islnk | default(false)"]
    assert "claude_policy | length > 0" in task["when"]
