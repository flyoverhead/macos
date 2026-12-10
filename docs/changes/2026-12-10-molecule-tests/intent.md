# Intent: molecule tests for every role, replacing the Tart harness

## Problem

The collection has lint and unit tests in CI (yamllint, ansible-lint, a collection build,
pytest over `tests/unit`), but no role ever runs against a Mac in CI.

The only end-to-end harness is local: `task vm-deploy` clones a Tart macOS VM and runs
`tests/playbook.yml` against it, by hand, on an Apple Silicon host. `task check` and
`task play` run the same playbook against the machine you're sitting at. The real
workstation is configured from new_lab (`playbooks/macos.yml`), not from `tests/`.

So regressions in `packages`, `ohmyzsh`, `claude`, `dock` and `osx` reach the workstation
before anything executes them. The other collections now run molecule in GitHub Actions;
this one should too, on macOS.

## Outcome

- Every role has a molecule scenario that runs converge, an idempotence pass and verify
  on GitHub-hosted macOS runners (free for public repositories). The target is the runner
  itself, an ephemeral VM, over a local connection.
  - **Runners:** `macos-15` and `macos-26`, both arm64. Intel is skipped: the roles assume
    `/opt/homebrew`, and Apple has ended Intel support.
- Verify checks the result, not only that tasks ran:
  - **packages:** the brew formulae and casks are installed, and the binaries are on the
    `PATH`;
  - **ohmyzsh:** the theme and plugins are in `.zshrc`, and `zsh -i -c exit` succeeds;
  - **claude:** the CLI runs `--version`, and `settings.json` holds the managed keys;
  - **dock:** `dockutil --find` shows the configured items and not the removed ones;
  - **osx:** `defaults read` returns each configured value.
- Parts that can't run on a runner are mocked or skipped, and the README says so. For
  example: Homebrew is preinstalled there, so the role's Homebrew install path isn't
  exercised.
- GitHub Actions runs only the changed scenarios on a pull request, and all of them on
  push to `main`, weekly and on manual dispatch. It uses the hardened selection script
  from the other collections.
- A second converge that reports `changed` fails the job.
- After CI passes, the README lists the tested macOS versions.
- The Tart harness is gone: `vm-*`, `check` and `play` tasks, `tests/playbook.yml` and inventory, the README section. `tests/unit` stays.

## Affected

- Repository `flyoverhead/macos`:
  - new `extensions/molecule/`;
  - `ci.yml` and the selection script;
  - Taskfile, README, CHANGELOG and `galaxy.yml`;
  - `tests/` (the playbook and inventory; `tests/unit` stays).
- Role behaviour and variables don't change. A bug a test exposes is fixed here only if
  it's small; otherwise it's recorded and split out.

## Constraints

- Free plans and open-source tools only.
- Nothing runs against the workstation. A molecule run on a machine that isn't a CI
  runner refuses to converge `localhost`.
- macOS runner minutes are slower and scarcer than Linux ones, so each scenario installs
  only what its role needs. For example, `packages` gets a small test list, not the full
  defaults.

## Decisions (2026-12-10)

1. **Local runs:** CI only. molecule refuses `localhost` outside CI. The Tart tasks,
   `tests/playbook.yml`, the inventory and the README section are removed.
2. **`task check` and `task play`:** removed. new_lab applies the real config.

## Open questions

- Unproven until the first CI run:
  - whether `dockutil` and the Dock restart work in the runner's session;
  - whether `osx_defaults` writes stick there.

## Links

- flyoverhead/k3s `docs/changes/2026-12-10-molecule-tests/`
