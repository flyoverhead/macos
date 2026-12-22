# Changelog

All notable changes to `flyoverhead.macos`.

## 3.2.0 - 2026-12-22

### Added

- **`vault_run`: secrets reach a program without passing through an agent's
  session.** The new role installs `vault-run`, which reads a secret from
  Vault, starts the one program its profile names and masks the secret in the
  output. MCP servers can start through it, so Claude Code's state file holds no
  token.
  **Action:** none; without `vault_run_profiles` the role does nothing.

### Changed

- CI tests macOS 27 only. macOS 15 and 26 are no longer tested.
  **Action:** none for macOS 27; on an older version, check a run with
  `--check --diff` first.

## 3.1.0 - 2026-12-22

### Added

- **`claude`: one policy for several config directories.** `claude_policy` is
  merged into every `settings.json` in `claude_policy_paths`. Scalars win and
  lists are added to the lists of the file, so each account keeps its own
  model, plugins and rules.
  **Action:** none; both variables are opt-in.

### Changed

- **`claude`: config directories are `0700` instead of `0755`.** With
  `CLAUDE_CONFIG_DIR` set, Claude Code keeps its state file, which can hold
  tokens, there at `0644`.
  **Action:** none, unless another user reads that directory.

## 3.0.4 - 2026-12-10

### Added

- Molecule scenarios for every role (`extensions/molecule/`), run in GitHub
  Actions on the `macos-15` and `macos-26` runners. Each converges its role on
  the runner with test-sized values, checks idempotence and verifies the
  result. A guard stops any molecule run outside a GitHub-hosted runner, so
  nothing converges the workstation. `extensions/` and `.github/` are excluded
  from the built collection.

### Changed

- README: macOS 15 and 26 (Apple Silicon) are listed as tested in CI.

### Fixed

- `packages`: the iTerm2 dynamic profile template read `iterm_guid`, but the
  task registers `packages_iterm_guid`, so the profile task always failed with
  `'iterm_guid' is undefined` when `iterm2` was in `packages_brew_casks`.
  Found by the new molecule scenario.

### Removed

- The Tart VM harness and the local playbook: the Taskfile `check`, `play`
  and `vm-*` tasks, `tests/playbook.yml`, `tests/inventory.yml`,
  `tests/ansible.cfg`, `tests/group_vars/` and `tests/host_vars/`. The unit
  tests in `tests/unit/` stay. The `.vagrant` ignore entries are gone too.

## 3.0.3

### Fixed

- **`claude`: `config | create settings` reported a change on every run.**
  Claude Code rewrites `settings.json` with raw unicode and its own key order;
  the role re-rendered it with `\uXXXX` escapes and, for a nested map equal to
  the managed one, the inventory's key order, so the file flapped between the
  two writers. The file is now compared as data and written only when a
  managed value differs, with unicode left unescaped. Real drift, such as a
  managed key missing from the file, is still written.
- **`claude`: `settings.json` owner, group and mode are enforced on every
  run** by a separate `config | set settings permissions` task, since the
  content task now skips when the data is unchanged.

## 3.0.2

### Fixed

- **`.zshrc` sourced `~/.fzf.zsh`, which nothing creates.** The `fzf` formula
  does not write that file; only its `install` script does, and the role never
  ran it, so fzf was installed but never loaded. The line is removed from the
  template and `fzf` from the default `ohmyzsh_dependencies`. An upgrade leaves
  an installed `fzf` formula in place.
- `/usr/local/sbin` is dropped from `$PATH`: it does not exist on Apple
  silicon Homebrew installs.

## 3.0.1

### Fixed

- **`zsh-history-substring-search` was sourced before
  `zsh-syntax-highlighting`.** The default `ohmyzsh_install_plugins` was in
  alphabetical order, and the list order is the source order. The
  history-substring-search script requires syntax-highlighting to be loaded
  first. The two entries are swapped. An inventory that sets its own list
  needs the same order.

## 3.0.0

### Changed

- **BREAKING: `ohmyzsh` uses starship instead of powerlevel10k.**
  powerlevel10k's README now says it has "very limited support", and the role
  copied an 1828-line `p10k configure` output verbatim, with no backup, every
  run. That file turned out to be the bundled `rainbow` preset plus 18
  settings. The role now installs the `starship` formula, starts it from
  `.zshrc`, and renders `~/.config/starship.toml` from
  `ohmyzsh_starship_settings`. The default is a two-line powerline prompt
  close to the old one: OS, directory and git on the left; status, duration,
  jobs, kubernetes, terraform, aws, virtualenv and time on the right. Lost:
  the transient prompt and the instant prompt, which starship lacks on zsh.
- `ohmyzsh_theme` and `ohmyzsh_theme_package` are removed, and so is
  `files/p10k.zsh`. An upgrade deletes `~/.p10k.zsh`; the `powerlevel10k`
  formula stays installed.
- `.zshrc` sources `~/.zshrc.d/*.zsh` last, for local additions that survive a
  run, and is checked with `zsh -n` before it replaces the old one.

### Added

- `ohmyzsh_starship_settings`, `ohmyzsh_starship_settings_extra` (merged
  recursively over it) and `ohmyzsh_starship_config_path`.

### Fixed

- **Homebrew formulae were only installed on a machine without Oh My Zsh.**
  `install.yml` as a whole was skipped once `~/.oh-my-zsh` existed, so a
  dependency or plugin added to the lists later was never installed. Only
  the clone was meant to run once, and `update: false` already ensures that.

## 2.2.0

### Added

- **`gitleaks` in the distributed pre-commit config.** The `gitleaks-system`
  hook (v8.30.1) scans staged changes with the Homebrew binary, the same check
  the inventory repo runs before a push. `pass_filenames: false` is set because
  upstream's hook definition omits it and `gitleaks git` takes one path only.
- `packages_pre_commit_dependencies` (default `[gitleaks, pre-commit]`),
  installed through Homebrew while `packages_pre_commit_install` is true. The
  hook used to assume both were already on `PATH`.

### Changed

- **The pre-commit payload in `roles/packages/files/` is the current org
  reference.** It was the 2024 set: no flux hook, no `--allow-multiple-documents`
  or `--maxkb`, one tflint hook, and a `.yamllint` that forced single quotes,
  forbade flow sequences and required `---`. `.ansible-lint` now skips
  `yaml[quoted-strings]`; `gitignore` gains `.ansible` and the terraform plan
  files.

## 2.1.1

### Fixed

- **`vscode_extension` failed every already-installed extension on current
  VSCodium.** Any stderr counted as an error unless it contained `[DEP0005]`.
  VSCodium 1.135 prints a Node `[DEP0169]` (`url.parse()`) warning on
  `--install-extension --force` with rc 0, so the upgrade path failed while
  the install had succeeded. Node deprecation warnings (`(node:N) [DEPnnnn]`
  and the `--trace-deprecation` hint) are now filtered line by line; any other
  stderr still fails. Previously a `[DEP0005]` anywhere hid every other line.
- `tests/unit/test_vscode_extension.py`.

## 2.1.0

### Changed

- **The VS Code `settings.json` is deep-merged instead of replaced.** It was
  templated with `force: true`, so every run deleted the settings changed in
  the editor since. Now the editor's file is the base, the role's settings
  (`templates/vscode.j2`) go over it, and the new
  `packages_vscode_settings` goes over both. The parsed content is compared,
  so formatting alone is not a change. A key removed from the variable stays
  in the file, and a `settings.json` with comments fails to parse.

### Added

- `packages_vscode_settings` (default `{}`).
- `tests/unit/test_vscode_config.py`.

### Fixed

- **`nanorc` included `share/nano/extra/*.nanorc`**, a directory Homebrew's
  nano does not install. The include is gone.

## 2.0.1

### Fixed

- **No more `INJECT_FACTS_AS_VARS` deprecation warnings.** The `claude`,
  `dock`, `ohmyzsh` and `packages` defaults, the Homebrew `PATH` in `dock` and
  `packages`, and the Rosetta check read facts through their injected
  top-level names (`ansible_user_dir`, `ansible_user_gid`, `ansible_env`,
  `ansible_architecture`), which ansible-core 2.24 stops providing. They now
  use `ansible_facts`. `ansible_user` is a connection variable, not a fact,
  and is unchanged. Resolved values are the same.
- **`tests/ansible.cfg` used the removed `community.general.yaml` callback**,
  so `task check` and `task play` stopped before the first task on
  community.general 12. It now uses the default callback with
  `callback_result_format = yaml`.

## 2.0.0

### Changed

- **Breaking: Claude Code moved out of `packages` into a new `claude` role.**
  `packages/tasks/claude.yml` and `claude_statusline.j2` are now
  `claude/tasks/config.yml` and `claude/templates/statusline.j2`, unchanged in
  behaviour. Every `packages_claude_*` variable is renamed `claude_*`
  (`claude_config_path`, `claude_settings`, `claude_md`,
  `claude_statusline_install`, `claude_json_path`, `claude_mcp_servers`), and
  the user, group and home come from `claude_user_*`. There is no fallback to
  the old names: rename them and add `flyoverhead.macos.claude` to the play,
  or the configuration silently stops being applied.
- **`packages_docker_config` is deep-merged** over `~/.docker/config.json`
  instead of replacing it, so the keys Docker Desktop keeps there
  (`currentContext`, `features`, `plugins`) survive. The parsed content is
  compared, so Docker Desktop's own formatting is not a change. The file is
  forced to `0600`. `templates/docker.j2` is gone.

### Added

- `claude_install` (default `false`) installs Claude Code with Anthropic's
  native installer, run as `claude_user_name`. `claude_version` is `stable`,
  `latest` or an exact version: a channel installs only when Claude Code is
  missing; an exact version is reinstalled whenever the installed one
  differs.
- `tests/unit/test_claude_install.py`, `tests/unit/test_docker_config.py`.

### Fixed

- **The Docker config was never written with the current cask name.** The block
  ran only when `docker` was in `packages_brew_casks`; Homebrew's cask is now
  `docker-desktop`, so `packages_docker_config` was silently ignored. Both
  names now enable it.
- **`.claude.json` reported `changed` on every run.** The MCP task forced the
  state file to `0600`, but Claude Code rewrites it atomically at `0644`, so
  each run flipped the mode back. The file is now `0600` only when the role
  creates it; an existing file keeps its mode.

### Documentation

- The collection README's Gotchas cover the Claude Code tasks, the pre-commit
  hook directory and the write-once iTerm2 profile, and are corrected:
  Homebrew and Oh My Zsh are cloned only on the first run (`update: false`),
  not "a run reflects upstream"; the Dock waits after each change, not between
  every item. The version badge read 1.0.0.

## 1.3.0

### Added

- **Claude Code configuration in `packages`.** `tasks/claude.yml` manages
  `settings.json`, `CLAUDE.md` and a `statusline.sh` in
  `packages_claude_config_path`. Each is opt-in: `packages_claude_settings`,
  `packages_claude_md` and `packages_claude_statusline_install` default to
  empty or false, and the include is skipped entirely when all three are.
- `settings.json` is deep-merged rather than templated, because Claude Code
  writes to it at runtime; key order of the existing file is preserved, so an
  unchanged run reports no change.
- User-scope MCP servers: `packages_claude_mcp_servers` is merged into
  `mcpServers` in `packages_claude_json_path`, replacing each listed server
  whole. The rest of the state file is preserved byte-for-byte in format
  (2-space indent, raw UTF-8, no trailing newline), and the file is set to
  `0600`.
- `tests/unit/test_claude_tasks.py`.

## 1.2.0

### Changed

- **`packages_pip` is installed with uv instead of pip.** `tasks/pip.yml`
  creates `packages_venv_path` with `uv venv`, pinned to Homebrew's `python3`
  exactly as the old `virtualenv_command` was, and populates it with
  `uv pip install`, pinned to `{{ packages_venv_path }}/bin/python`. The
  variable keeps its name and meaning, and `packages_venv_path` is unchanged,
  so `vscode.j2` and `ohmyzsh`'s `zshrc.j2` need no edit.
- The role now fails with an explanation when `uv` is absent from
  `packages_brew`, instead of reporting `command not found`.
- **`--check` no longer reports what the venv and install tasks would do.**
  Both are `ansible.builtin.command`, which has no check-mode support, so
  under `--check --diff` they now show as *skipped* rather than *changed*;
  `ansible.builtin.pip` reported real check-mode diffs.

### Added

- `tests/unit/`, following `flyoverhead.server`'s convention, and a
  `task test` target. `ansible.builtin.command` is skipped under `--check`,
  so the existing check-mode play cannot see these tasks at all.

### Removed

- The venv no longer contains `pip`. `uv venv` does not seed one; add
  `--seed` to the `create virtualenv` task if something calls
  `<venv>/bin/pip` directly.

## 1.1.0

### Added

- **`ohmyzsh_extra_fpath`** — directories prepended to `$fpath` before
  `compinit`, for completions owned by other tools (Docker Desktop, OpenSpec).
  Anything appended to `.zshrc` after `compinit` is never registered.
- **`ohmyzsh_ssh_add_args`** — `ssh-add-args` for the ssh-agent plugin, so a key
  can be loaded into the keychain. `ohmyzsh_ssh_key_file` already accepted a
  directory, which loads every key in it.
- **`ohmyzsh_kubectl_completion`** — kubectl completions, mirroring
  `ohmyzsh_task_completion` including the `command -v` guard.
- `b64e`/`b64d` helpers, and a guarded `. "$HOME/.local/bin/env"` for tool
  installers that write one.

### Fixed

- **`zsh-autocomplete` completions are registered again.** Its functions live in
  a `Completions/` directory that only joins `$fpath` when the plugin is
  sourced, which happens after Oh My Zsh has run `compinit` — so they were never
  registered and completion could raise
  `command not found: _autocomplete__unambiguous`.

### Changed

- **`ci-run` gained what the hand-maintained copy had:** a Vault re-login when
  the token has expired, `--network host`, `GL_USER_TOKEN`, `TF_STATE_NAME`, the
  ansible ssh key mount and `--init-file .env`.
- **Dropped `autoload -Uz compinit && compinit` from `.zshrc`.** It ran against
  the default `~/.zcompdump` while Oh My Zsh immediately ran `compinit` again
  against its own, leaving a stray dump file and no benefit.

## 1.0.0

Initial release. The four macOS workstation roles were extracted from a
playbook repository, where they lived as loose local roles under `roles/`
alongside an inventory, a `vault_pass` and a `group_vars/all.yml` carrying one
operator's entire configuration. Each role gained a README, a corrected
`meta/main.yml` and empty defaults; the opinionated configuration moved out to
the consuming inventory.

### Added

- `galaxy.yml`, `meta/runtime.yml`, `CHANGELOG.md`, `.gitignore`, and a
  `build_ignore` so the published tarball stops shipping the test harness and
  the linter configs.
- A `tests/` harness — `ansible.cfg`, `inventory.yml`, `playbook.yml`,
  `group_vars/` and `host_vars/` — replacing the playbook, inventory and
  variable files that used to sit in the repository root. It targets
  `localhost` by default and a Tart VM when `ANSIBLE_HOST` is set.
- A README per role, and a collection README following the format shared with
  the other `flyoverhead` collections.
- `plugins/modules/vscode_extension.py`, moved out of
  `roles/packages/library/`. It gained `DOCUMENTATION`, `EXAMPLES` and `RETURN`
  blocks, check-mode support, and an `action` return value. Callers now address
  it as `flyoverhead.macos.vscode_extension`.
- **packages**: `packages_ssh_hosts`, `packages_binary_path`,
  `packages_pre_commit_install`, `packages_pre_commit_configs`,
  `packages_homebrew_version`. `packages_git_config` and
  `packages_pre_commit_hooks_path` are now declared in `defaults/` — they were
  read by tasks but had no default at all, so the role only worked when the
  consuming inventory happened to define them.
- **ohmyzsh**: `ohmyzsh_vault_addr`, `ohmyzsh_exports`, `ohmyzsh_ci_registry`,
  `ohmyzsh_ci_images`, `ohmyzsh_repo`, `ohmyzsh_version`, `ohmyzsh_shell`,
  `ohmyzsh_theme_package`, `ohmyzsh_task_completion`,
  `ohmyzsh_history_substring_bindkeys`.
- **dock**: `dock_brew_clear_cache`, `dock_apply_timeout`.
- **osx**: `osx_reload_services`, and `osx_type_map` in `vars/`.
- `Taskfile.yml` gained `install`, `lint`, `build` and `check` targets, and the
  VM targets are prefixed `vm-`.

### Fixed

- **dock — dock items were reordered on every run.** The slot number was
  regexed out of the registered result *dictionary* rather than its `stdout`,
  so the comparison against the desired position never matched and
  `dockutil --move` always ran. It now reads `stdout`, and re-reads the item
  after an add rather than reusing a stale result.
- **dock — a dock item that dockutil could not find aborted the play.**
  `dock_item_section` was set by a `set_fact` guarded on `rc == 0` but read
  unconditionally by the next task's `when`. It now defaults to an empty
  string.
- **dock — the `dockutil --find` guard tested an attribute that never
  exists.** `failed_when` inspected `.msg`, which a successful `command` does
  not set. A missing item is a normal answer here, so it is now
  `failed_when: false`.
- **dock could not run without `packages`.** Its handler read
  `homebrew_cache_path` and `packages_brew_clear_cache`, both facts of the
  `packages` role. It now registers its own cache path and reads
  `dock_brew_clear_cache`.
- **osx — every entry that omitted `type` failed.** The fallback was
  `item.value | type_debug`, which yields Python type names (`str`, `bool`),
  while `osx_defaults` expects its own vocabulary (`string`, `bool`). An
  explicit map in `vars/main.yml` translates them, defaulting to `string`.
- **osx — the reload handler failed on any machine where one of the three
  processes was not running.** `killall` exits 1 in that case, which is not an
  error here. It is now `failed_when: rc not in [0, 1]`, with `changed_when`
  tied to a successful signal.
- **ohmyzsh — `url` and `branch` in `ohmyzsh_install_plugins` were dead
  configuration.** Only `name` was ever passed, to `community.general.homebrew`
  — the plugins have always come from Homebrew, never from the git repositories
  those fields named. The variable is now a list of `name`/`source` mappings,
  and `.zshrc` sources each one from the Homebrew share directory instead of
  hardcoding four plugin filenames.
- **ohmyzsh — `ohmyzsh_force_reinstall` reinstalled nothing.** `main.yml`
  branched on it but no task ever removed the existing `~/.oh-my-zsh`.
- **ohmyzsh — `.zshrc` sourced powerlevel10k twice** and contained a bare
  `source ${share_path}/`, which sources a directory.
- **ohmyzsh — `eval "$(task --completion zsh)"` broke every shell on a machine
  without go-task.** It is now guarded by a `command -v` check.
- **ohmyzsh — the `fc-cache` handler was unreachable and unusable.** Nothing
  notified it, and `fc-cache` is not present on a stock macOS. Removed; the
  fonts come from the `font-meslo-for-powerlevel10k` cask.
- **packages — the deployed `pre-commit` wrapper hardcoded one operator's home
  directory.** It now templates `packages_pre_commit_hooks_path`, and runs
  under `set -euo pipefail`.
- **packages — `~/.ssh/config` was written from a template containing no
  variables**: a fixed list of hosts, users, addresses and ports. It is now
  rendered from `packages_ssh_hosts`, and skipped entirely when that is empty.
  The directory is created first at `0700` and the file written `0600`;
  previously `blockinfile` was asked to create the file without its parent, at
  `0644`.
- **packages — the binary installer ignored `packages_tmp_path`**, using `/tmp`,
  and set `mode: '0644'` on the unarchive destination *directory*, stripping
  the traversal bit. The download now retries.
- **packages — the DMG installer deleted the whole of `packages_tmp_path`**
  after each image, which is shared with the binary installer. It now removes
  only that image's own artefacts, detaches the image in an `always` block so a
  failed copy cannot leak a mountpoint, copies with `mode: preserve` instead of
  forcing `0755` across a bundle, and fails with a clear message when the image
  contains no `.app` at the top level.
- **packages — the Homebrew cache handler dereferenced an unregistered
  variable.** `homebrew_cache_path` is only registered inside `brew.yml`, which
  is skipped when no brew packages are requested.
- **packages — `loop_var` was named `vscode_extension`, shadowing the
  module.** Renamed to `extension`, which the FQCN call requires.
- **packages — `brew | taps`, `brew | cask` and `brew | packages` each carried
  a redundant `when: <list> | length > 0`** guarding a loop over that same
  list, which an empty loop already handles.
- **packages — the role re-gathered facts.** `detect.yml` opened with an
  explicit `ansible.builtin.setup` although the play already gathers.
- **packages — Rosetta installation is now skipped on Intel**, where the
  installer refuses, via `ansible_architecture == 'arm64'`.
- **packages — the Homebrew directory structure was never created.**
  `packages_brew_folders` was defined and documented but no task consumed it.
- Three roles set a boolean with `'{{ true if x else false }}'`, where the
  condition is already the boolean.
- `force: True` is now `true`.

### Changed

- **Every list and dictionary variable defaults to empty.** The roles ship no
  packages, no casks, no dock items and no defaults; the configuration belongs
  to the consuming inventory. `tests/group_vars/` carries a worked example.
- **Licence is `GPL-3.0-only`**, and the author is `flyoverhead`. The role
  metadata previously said MIT and `Positive Technologies`.
- **ansible-core `>=2.16`.** The roles required `2.15` while the README badge
  claimed `2.18+`.
- **`community.crypto` is no longer a dependency.** It was declared in
  `requirements.yml` and used nowhere. `community.general` is the only
  dependency, pinned `>=8.0.0`.
- **`requirements.txt` is `ansible-core>=2.16`.** It previously installed
  `ansible`, `ansible-lint`, `github3.py`, `jmespath`, `passlib` and `yamllint`
  — lint tooling and unused libraries, none of them a runtime dependency.
- `dock`, `osx` and `packages` no longer claim Debian `bookworm`/`bullseye`
  support in `meta/main.yml`. `osx_defaults`, `dockutil` and Homebrew casks are
  macOS-only. `dock` and `osx` also carried `description: Oh-my-zsh
  configuration` and the `ohmyzsh` tag, from a copy-paste.
- The `nano` configuration is now conditional on `nano` being installed,
  matching how the iTerm2, VS Code and Docker blocks already behaved.
- Registry credentials and the git signing key are written with `no_log: true`,
  and `~/.docker/config.json` is created `0600` rather than `0644`. The
  `git_config` loop label printed every value.
- The pre-commit configuration the `packages` role deploys was repinned:
  `pre-commit-hooks` v5.0.0 → v6.0.0, `pre-commit-terraform`
  v1.96.1 → v1.106.0, `ansible-lint` v24.9.2 → v26.4.0, `yamllint`
  v1.35.1 → v1.38.0.
- The payload `.gitignore` in `roles/packages/files/` ships as `gitignore`,
  without the leading dot, and is renamed on copy. Git reads any file named
  `.gitignore` as ignore rules for its directory, and that file's contents
  listed the four linter configs sitting beside it — so the collection would
  have been published without the configs it exists to deploy.
- The test VM is `macos-tahoe-base` rather than `macos-sequoia-base`.

### Check mode

`ansible-playbook --check --diff` now completes against a Mac this collection
has already configured. Every read-only probe that a later task branches on —
`dockutil --find`, `brew --cache`, `uuidgen` — carries `check_mode: false`,
because `command` skips itself in a check run and a skipped result has no
`stdout` to read. `which dockutil` was replaced by a `stat`, which needs no
exemption. Each role README states what a check run does and does not cover.
