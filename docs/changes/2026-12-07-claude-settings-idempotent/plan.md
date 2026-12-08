# Plan: claude settings task reports a change only on real drift

Tier: standard. Bug fix inside `roles/claude`; no variable, default or interface change.

## Problem

`config | create settings` reports `changed` on every run against a `settings.json` that Claude
Code has rewritten, although no managed value differs (observed 2026-12-07 with `-t claude`).
Two causes, both reproduced by `tests/unit/test_claude_settings_idempotence.py`:

1. `to_nice_json` escapes non-ASCII by default (`ensure_ascii=True`); Claude Code writes raw
   UTF-8 (`→`, `—`), so the rendered text differs.
2. Ansible's `combine` (`merge_hash`) returns the managed copy when a nested dict is equal to the
   current one, so equal `permissions` come back in the inventory's key order (`allow, ask,
   deny`) instead of Claude Code's (`allow, deny, ask`). The file flaps between the two writers.

The third diff item of that run, `"model": "opus[1m]"` added, was real drift and must stay a
change.

## Approach

Compare data, not text. Compute the current data and the merged data once as task `vars`; write
only when they differ (or the file is missing). When writing, keep UTF-8 unescaped
(`ensure_ascii=False`) and keep `sort_keys=False`.

## Tasks

1. `roles/claude/tasks/config.yml`, `config | create settings`: add task `vars`
   `claude_settings_before` (parsed current file or `{}`) and `claude_settings_after`
   (`claude_settings_before | combine(claude_settings, recursive=True)`); add
   `when: not claude_settings_file.stat.exists or claude_settings_after != claude_settings_before`;
   render `claude_settings_after | to_nice_json(indent=2, sort_keys=False, ensure_ascii=False)`.
   Test: `tests/unit/test_claude_settings_idempotence.py` (locked) passes 4/4. Done when it passes
   unchanged.
2. `tests/unit/test_claude_role.py`: the two string assertions on `content`
   (`claude_settings_current.content`, `combine(... recursive=True)`, `sort_keys=False`) follow
   the code to the task `vars`; add `ensure_ascii=False`. Done when `task test` passes.
3. `roles/claude/README.md`: the merge bullet says a run is reported as changed only when a
   managed value differs, not on Claude Code's key order or unicode; Check mode section likewise.
4. Release metadata per repo practice: `galaxy.yml` 3.0.2 → 3.0.3, README version badge,
   `CHANGELOG.md` `## 3.0.3` / `### Fixed` entry.

## Verification

```sh
cd tests/unit && python3 -m pytest -q          # task test
ansible-lint && yamllint .                        # task lint (CI lint job runs the same)
cd tests && ansible-playbook playbook.yml --syntax-check
```

After release (user): bump `flyoverhead.macos` to 3.0.3 in lab `requirements.yml`, reinstall,
then run `-t claude` twice with Claude closed; the second run must report `changed=0`.

## Deviations

- 2026-12-07: verification added an end-to-end `ansible-playbook --check --diff` run of
  `tasks/config.yml` on a synthetic `settings.json` in a scratch directory: equal data in Claude
  Code's order with raw unicode → `create settings` skipped; a missing managed `model` → changed,
  diff adds only `model` and keeps the unicode raw.
- 2026-12-07: code review (verdict: ready to merge; checked end to end on ansible-core 2.16.20 and
  2.21.5). Accepted and fixed:
  - Owner, group and mode were enforced only on a write; a new `config | set settings
    permissions` task enforces them on every run (scratch e2e: 0600 → changed to 0644; 0644 →
    ok). Claude Code writes the file 0644 as the user, so it does not flap.
  - The idempotence test imported `trust_as_template`, which exists only in 2.19+; it now falls
    back to identity (15 passed on 2.16.20).
  - Role README Check mode paragraph rewrapped.
- 2026-12-07: code review findings declined by the user:
  - `1 == true` and `1 == 1.0` compare equal, so a type-only change (int vs bool or float) is not
    written. Rare; string vs bool and string vs int are detected.
  - `not claude_settings_file.stat.exists or` in the `when` is redundant inside the
    `claude_settings | length > 0` block; kept as intent.
