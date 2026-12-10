# Plan: molecule tests for every role, replacing the Tart harness

Tier: feature. Spec: `spec.md` in this folder.

## Tasks

1. **Harness.**
   - Files:
     - `extensions/molecule/{config.yml,requirements.txt,requirements.yml}`;
     - `extensions/molecule/inventory/hosts.yml`, with `localhost` on a local connection;
     - `extensions/molecule/utils/playbooks/{guard.yml,create.yml,destroy.yml}`.
   - Test: `molecule converge -s osx` on this Mac.
   - Done when: it fails in the guard, before any role task.
2. **Scenarios:** `extensions/molecule/{packages,ohmyzsh,claude,dock,osx}/` with
   `molecule.yml`, `converge.yml` (guard first, then the role with the spec's test vars)
   and `verify.yml`.
   - Test: `ansible-playbook --syntax-check` for each converge and verify; `ansible-lint`.
   - Done when: all ten pass the syntax check and lint.
3. **CI.**
   - `.github/scripts/molecule-scenarios.sh`: runners `macos-15` and `macos-26`, the
     hardened selection, role dependencies from `converge.yml`.
   - `.github/workflows/ci.yml`: add a changes job, and a molecule job with
     `runs-on: ${{ matrix.distro }}`, the schedule and workflow_dispatch.
   - Test: shellcheck; actionlint; a dry run of the script in a Debian container for push,
     role change, scenario-only, docs only, empty base and bad base.
   - Done when: each case selects as in the spec.
4. **Tart removal and docs.**
   - Delete `tests/{ansible.cfg,inventory.yml,playbook.yml,group_vars,host_vars}`.
   - `Taskfile.yml`: drop `check`, `play` and the `vm-*` tasks, and the `VM_*` vars.
   - `galaxy.yml` build_ignore.
   - README: requirements, Testing section, the Tart link.
   - CHANGELOG `2026-12-10`.
   - Test: `ansible-galaxy collection build`, then list the tarball.
   - Done when: no test or docs files are in it, and no Tart mention is left.
5. **CI iterations:** with your approval, push and open the PR. Fix what the first runs
   expose, one push at a time, and record each fix in Deviations.
   - Done when: all 10 molecule jobs and lint pass.
6. **After CI is green:** the README Supported OS section lists macOS 15 and 26 (arm64)
   as tested; role `meta` stays `MacOSX all`. Then squash into one signed commit.

## Verification

- `yamllint -c .config/yamllint.yml .`
- `ansible-lint -c .config/ansible-lint.yml`
- `python3 -m pytest -q tests/unit`
- `shellcheck .github/scripts/molecule-scenarios.sh`
- `actionlint .github/workflows/ci.yml`
- `molecule converge -s osx` locally fails in the guard.
- `ansible-galaxy collection build`, then `tar -tzf` on the result.
- CI on the PR: lint, changes and the 10 molecule jobs.

## Deviations

- 2026-12-10, task 1: the guard was tested with `molecule create -s osx`, not
  `converge`, so a broken guard couldn't run a role on the workstation. create runs
  only the guard, and it failed with the guard's message. converge imports the same
  guard play first.
- 2026-12-10, task 2: the test values live in `<scenario>/vars/main.yml`, shared by
  converge and verify. ansible-lint parsed a bare `vars.yml` as a playbook.
- 2026-12-10, task 5, first CI run: both `packages` jobs failed in converge with
  `'iterm_guid' is undefined`. The template read `iterm_guid`, the task registers
  `packages_iterm_guid` (a bug since 1.0.0). Fixed the template. `dock` on
  macos-15 never got a runner (GitHub capacity) and is rerun on its own.
