# Spec: molecule tests for every role, replacing the Tart harness

Intent: `intent.md` in this folder.

## Approach

Each scenario converges one role on the GitHub-hosted macOS runner it runs on: an
ephemeral VM with passwordless sudo and Homebrew in `/opt/homebrew`. The connection is
local. There is nothing to create or destroy, so `create.yml` and `destroy.yml` only run
a guard.

Rejected:
- **Tart VMs in CI:** GitHub-hosted runners can't nest virtualization.
- **Local molecule runs against the workstation:** unsafe; the intent rules them out.
- **One scenario running the whole stack:** a `dock` or `osx` change would wait on the
  `packages` installs, which are slow on macOS runners, and a failure would point at
  five roles at once.

### Guard

`utils/playbooks/guard.yml` asserts `GITHUB_ACTIONS == 'true'` and
`RUNNER_ENVIRONMENT == 'github-hosted'`. Otherwise it fails with "molecule here converges
the machine it runs on; it only runs on GitHub-hosted runners".

`create.yml` imports it, and so does every scenario's `converge.yml` before its role play,
so a bare `molecule converge` stops too. This is the only thing between a mistyped local
command and the workstation.

### Scenarios and runners

| Scenario | Runners | Converge vars (test-sized) | Verify |
|---|---|---|---|
| `packages` | macos-15, macos-26 | see below | see below |
| `ohmyzsh` | macos-15, macos-26 | role defaults | `~/.oh-my-zsh` is a git checkout; `.zshrc` sources oh-my-zsh and lists the configured plugins; the four plugin formulae and `starship` are installed; `starship.toml` exists; the user's shell is `ohmyzsh_shell`; `zsh -i -c exit` exits 0 |
| `claude` | macos-15, macos-26 | `claude_install: true`, a two-key `claude_settings`, a `claude_md`, `claude_statusline_install: true`, one stdio MCP server | `claude --version` succeeds; `settings.json` contains the managed keys; `CLAUDE.md` equals `claude_md`; `statusline.sh` is executable; `.claude.json` has the MCP server |
| `dock` | macos-15, macos-26 | add `/System/Applications/Calculator.app` at position 2; remove `Podcasts` and `TV` | `dockutil --find Calculator` succeeds and reports position 2; every name in `dock_items_remove` is absent |
| `osx` | macos-15, macos-26 | the old `tests/group_vars/osx.yml` list (dock, finder, trackpad, a typeless global and an array) | `defaults read` (via `community.general.osx_defaults` `state: list`) returns each configured value |

That's 10 jobs. The free plan runs 5 macOS jobs at a time, so a full run queues in two
waves. The selection script reads the runner labels from one variable,
`runners=(macos-15 macos-26)`.

**packages test vars:**
- `packages_brew`: `jq`, `uv`, `python3`;
- `packages_brew_casks`: `iterm2`;
- `packages_binary`: tflint's darwin_arm64 zip;
- `packages_dmg`: Rectangle's dmg (small, `.app` at the image top level);
- `packages_pip`: `yamllint`;
- `packages_git_config`: `user.name` and `user.email` with test values;
- `packages_ssh_hosts`: one stanza;
- `packages_rosetta_install: true`;
- `packages_pre_commit_install` stays at its default, `true`.

**packages verify:**
- `brew list` shows each formula and cask, plus `gitleaks` and `pre-commit`;
- `/usr/local/bin/tflint --version` and `/Applications/Rectangle.app` exist;
- `~/.venv/bin/yamllint --version` runs;
- `git config --global` returns the values;
- `~/.ssh/config` holds the managed block with mode 0600;
- the pre-commit hook script is executable;
- the iTerm2 dynamic profile exists;
- Rosetta's marker file exists.

### Inventory

A single host, `localhost`, with:
- `ansible_connection: local`;
- `ansible_python_interpreter: '{{ ansible_playbook_python }}'`;
- `ansible_user: '{{ lookup("env", "USER") }}'`.

The role defaults derive the user's group and home from facts.

## Interfaces

- No role variable, default or behaviour changes are planned. A bug the scenarios expose
  is fixed only if it's small, and is recorded in plan.md.
- **Taskfile:** `install`, `lint`, `test` and `build` stay. `check`, `play`, `vm-deploy`,
  `vm-provision`, `vm-play` and `vm-destroy` go. There's no `task molecule`, because
  molecule doesn't run locally.
- **`tests/`:** `ansible.cfg`, `inventory.yml`, `playbook.yml`, `group_vars/` and
  `host_vars/` go; `tests/unit/` stays.
- **`galaxy.yml` build_ignore:** gains `extensions` and `.github` if missing.

## Behaviour

- Each scenario's sequence is: create (guard), converge, idempotence, verify. A second
  converge that reports `changed` fails.
- **dock:** converge adds Calculator and removes Podcasts and TV where present. The
  idempotence run must find Calculator in place and the others gone, and change nothing.
- **Unproven, settled by the first CI run:**
  - whether the runner's GUI session has a Dock that `dockutil` can drive;
  - whether `killall Dock` and the other reloads work.

  If the Dock isn't available, the `dock` scenario verifies the plist `dockutil` writes
  (`defaults read com.apple.dock persistent-apps`) instead of the live Dock, and the
  README records it.
- **ohmyzsh:** if `chsh` (`ansible.builtin.user` `shell`) can't change the runner user's
  shell, that task is reported and the gap recorded. The role is not changed to dodge it.
- **CI selection:**
  - A pull request runs the scenarios whose role or `converge.yml`-named role changed,
    on both runners.
  - A harness change runs all 10.
  - Push to `main`, the Monday schedule and `workflow_dispatch` run all 10.
  - The script keeps the hardened error handling.
- The existing `lint` job, including pytest over `tests/unit`, is unchanged.

## Rollback

Revert the PR.

## Testing

- The first CI run of the PR is also the spike: there is no local macOS target.
  Iterations on the branch push one PR update at a time. Each runs only the touched
  scenarios, so at most 10 macOS jobs.
- yamllint, ansible-lint (production profile), pytest, shellcheck and actionlint pass
  locally.
- A dry run of the selection script covers push, a role change, a scenario-only change,
  docs only, an empty base and a bad base.
- The collection build excludes `extensions/`, `.github/` and `docs/`.

## Out of scope

- The role's Homebrew install path: Homebrew is preinstalled on runners, and removing it
  first would cost minutes per run for little coverage.
- VS Code extensions and settings (no VS Code on the runner).
- Docker config (it needs the Docker Desktop cask).
- `packages_brew_upgrade`.
- Intel Macs.
- Local runs of any kind.
