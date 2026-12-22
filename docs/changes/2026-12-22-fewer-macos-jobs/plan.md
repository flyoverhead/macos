# Plan: fewer macOS jobs per change

Tier: standard. No role changes.

## Why

A molecule job takes 4 to 6 minutes, but GitHub has few macOS runners. Any change to `galaxy.yml`,
and so every release, started all scenarios on two macOS versions. One pull request that changed a
single role ran 30 jobs in four attempts and took 115 minutes.

## Tasks

1. `galaxy.yml` starts all scenarios only when something other than `version` changed.
2. A pull request uses `macos-26`. `main`, the weekly run and manual runs use both versions.
3. A push to `main` tests the changed roles. Each push has its own concurrency group, because the
   next push would otherwise cancel tests that no later push repeats.

Files: `.github/scripts/molecule-scenarios.sh`, `.github/workflows/ci.yml`; test
`tests/unit/test_molecule_scenarios.py`; done when the tests that failed before pass.

## Accepted

- A problem that exists only on macOS 15 shows up after the merge, before the release.
- Unchanged roles are tested weekly and no longer at every merge.

## Verification

- `task test`, `ansible-lint`, `yamllint` on tracked files, `actionlint` and `shellcheck` if installed
- the script run on the real history: the merged pull request 20 needs one job

## Deviations
