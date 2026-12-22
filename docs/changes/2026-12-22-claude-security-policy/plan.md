# Plan: one Claude Code security policy for several config directories

Tier: feature. Spec: `spec.md` in this folder.

## Tasks

1. **Settings block works on a list of files, no behaviour change.**
   - Files: `roles/claude/tasks/config.yml`, `tests/unit/test_claude_settings_idempotence.py`,
     `tests/unit/test_claude_role.py`.
   - `check settings`, `read settings`, `create settings` and `set settings permissions` loop over
     the target files. The only target is still `claude_config_path/settings.json`.
   - The test helper `_run` takes the target path and passes looped results. The assertions of the
     existing tests stay as they are, except where they name a variable that became a loop item.
   - Test: `python3 -m pytest -q test_claude_settings_idempotence.py test_claude_role.py`.
   - Done when: every existing case passes against the looped task.

2. **Policy variables and merge.**
   - Files: `roles/claude/defaults/main.yml`, `roles/claude/tasks/config.yml`,
     `roles/claude/tasks/main.yml`, new `tests/unit/test_claude_policy.py`.
   - Failing tests first, one per case in the spec: no policy, combined lists, stable second run,
     stable after an appended rule, `claude_settings` lists replaced with the policy on top,
     `claude_settings` kept out of other files, missing file created.
   - Then add `claude_policy` and `claude_policy_paths`, extend the target list, merge with
     `combine(claude_policy, recursive=True, list_merge='prepend_rp')`, and let `main.yml` run
     `config` when only a policy is set.
   - Test: `python3 -m pytest -q test_claude_policy.py`.
   - Done when: the new tests fail before the role change and pass after it.

3. **Owner-only config directories.**
   - Files: `roles/claude/tasks/config.yml`, `tests/unit/test_claude_role.py`.
   - Failing test first: mode `0700`, and the loop covers `claude_config_path` and the parent of
     every policy path.
   - Done when: that test passes.

4. **Molecule scenario.**
   - Files: `extensions/molecule/claude/molecule.yml`, `converge.yml`, `verify.yml`,
     `vars/main.yml`.
   - A prepare step writes a second `settings.json` with its own model and deny rule. `verify.yml`
     checks that these survive, that the policy is in both files, and that both directories are
     `0700`.
   - Done when: `ansible-playbook --syntax-check` passes locally. The real run is in GitHub
     Actions, after a push.

5. **Docs and version.**
   - Files: `roles/claude/README.md`, `CHANGELOG.md`, `galaxy.yml`.
   - README: both variables, the list rule, the limit on removing entries, the warning about system
     paths, the `0700` mode. Changelog section `3.1.0 - 2026-12-22`.
   - Done when: the README table lists every variable in `defaults/main.yml`.

Each task is one signed commit on `feat/claude-security-policy`. The artifacts go in with task 1.

## Verification

Independent gates, run in parallel from the collection root:

- `task test`
- `ansible-lint`
- `yamllint .`

Then `pre-commit run --all-files`, on its own because its hooks can rewrite files.

After that: self-review against `spec.md`, a code review, and a security review, because the change
affects credential protection. A local converge is not possible: the molecule guard blocks it on a
workstation. Until GitHub Actions has run, the role is proven by unit tests only.

## Deviations

- 2026-12-22, after review: policy paths are checked before any change. `~` would have sent the
  policy to root's home, and a system path would have become owner-only.
- 2026-12-22, after review: paths are normalised, and symlinked settings files are refused when a
  policy is set. Two spellings of one file made the policy disappear on alternate runs.
- 2026-12-22, after review: settings are read with `become` and `no_log`, and their content is no
  longer a loop item. The directories are now `0700`, and `env` in the file can hold tokens.
- 2026-12-22: loop lists use `unique` instead of `union`, which does not keep the order.
