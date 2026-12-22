# Plan: test on macOS 27 only

Tier: standard. No role changes.

## Why

The collection is used on macOS 27, which CI did not test. macOS runners are scarce, and three
versions would mean three jobs per scenario.

## Tasks

1. Every pipeline uses the `xcode-27` runner, GitHub's image with macOS 27. Files:
   `.github/scripts/molecule-scenarios.sh`; test `tests/unit/test_molecule_scenarios.py`; done when
   the changed tests pass.
2. README and changelog name macOS 27 as the only tested version.

## Accepted

- A problem that exists only on macOS 15 or 26 is not found any more.

## Verification

- unit tests, `ansible-lint`, `yamllint`, `shellcheck`, `actionlint`
- the pull request changes the selection script, so it runs all scenarios on macOS 27 once

## Deviations
