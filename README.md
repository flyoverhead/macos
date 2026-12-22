# `flyoverhead.macos`

[![Version](https://img.shields.io/badge/version-3.2.0-blue)](galaxy.yml)
[![ansible-core](https://img.shields.io/badge/ansible--core-%E2%89%A52.16-black?logo=ansible&logoColor=white)](https://docs.ansible.com/ansible-core/devel/index.html)
[![License](https://img.shields.io/badge/license-GPL--3.0--only-green)](https://www.gnu.org/licenses/gpl-3.0)
[![Platform](https://img.shields.io/badge/platform-macOS%2027-000000?logo=apple&logoColor=white)](#-supported-os)
[![Roles](https://img.shields.io/badge/roles-6-orange)](#-roles)

macOS workstation configuration: Homebrew and the software on top of it, a zsh
login shell, Claude Code, Vault secrets for its tools, the Dock, and system
preferences.

These roles configure a Mac you already have. Every list they take defaults to
empty, so the collection installs nothing until an inventory tells it what to
install.

## 🚀 Quick Start

### Requirements

- `ansible-core >=2.16`

- Collections: `community.general >=8.0.0`

- macOS on Apple Silicon, with an administrator account for `become`

- `uv`, from `packages_brew`: `roles/packages/tasks/pip.yml` hard-fails
  without it

- Task `>=3.20`, for the lint, unit test and build tasks

### Installation

Installing the collection dependencies:

```bash
ansible-galaxy collection install -r requirements.yml
uv pip install --python "$HOME/.venv/bin/python" -r requirements.txt
```

Installing the collection itself:

```bash
ansible-galaxy collection install git+https://github.com/flyoverhead/macos.git
```

### Roles usage

Full documentation and usage examples of role `<role>` can be found in
`roles/<role>/README.md`.

Run `flyoverhead.macos.packages` first. It installs Homebrew, which other roles
depend on, plus the applications that `dock` places, the font that
makes the `ohmyzsh` prompt render and the `jq` the `claude` status line needs.
`dock` needs `dockutil` and the applications themselves, so it goes after
`packages`. `vault_run` needs the Vault client, also from `packages`; run it
before `claude` when MCP servers start through it. `osx` is independent of the
rest.

### Example Playbook

```yaml
---
- hosts: workstation
  gather_facts: true
  roles:
    - flyoverhead.macos.packages
    - flyoverhead.macos.ohmyzsh
    - flyoverhead.macos.vault_run
    - flyoverhead.macos.claude
    - flyoverhead.macos.dock
    - flyoverhead.macos.osx
```

Worked, test-sized configurations for each role are in
`extensions/molecule/<role>/vars/main.yml`, which is what CI runs.

## 🖥 Supported OS

| OS | Status |
| :--- | :--- |
| macOS 27 (Apple Silicon) | Tested in CI (`xcode-27`) |

Apple Silicon only. `packages_homebrew_root_path` defaults to `/opt/homebrew`,
which is the Apple Silicon prefix; an Intel Mac needs it set to
`/usr/local`, and `vault_run` stops there because Homebrew owns that directory.
Rosetta installation is skipped on Intel automatically.

## 📦 Roles

| Name | Description |
| :--- | :--- |
| [`packages`](roles/packages/README.md) | Homebrew, formulae, casks, DMGs, binaries, uv; git, ssh, nano, vim, iTerm2, VS Code and Docker configuration |
| [`ohmyzsh`](roles/ohmyzsh/README.md) | Oh My Zsh, starship prompt, plugins, `.zshrc` |
| [`claude`](roles/claude/README.md) | Claude Code: native install, `settings.json`, `CLAUDE.md`, status line, MCP servers |
| [`dock`](roles/dock/README.md) | Dock contents and ordering via dockutil |
| [`osx`](roles/osx/README.md) | System preferences via the `defaults` database |
| [`vault_run`](roles/vault_run/README.md) | Command that gives a Vault secret to one program and masks it in the output |

## 🔌 Modules

| Name | Description |
| :--- | :--- |
| `flyoverhead.macos.vscode_extension` | Installs, upgrades and removes VS Code / VSCodium extensions |

```yaml
- name: Install an extension
  flyoverhead.macos.vscode_extension:
    executable: codium
    name: redhat.ansible
    state: present
```

## ⚠️ Gotchas

- **Configuration files are replaced, not merged.** `~/.zshrc`, `~/.config/starship.toml`,
  `~/.vimrc`, `~/.config/nano/nanorc` and the
  pre-commit hook directory are rewritten on every run, as are Claude Code's
  `CLAUDE.md` and `statusline.sh` when enabled. `.zshrc` and `starship.toml`
  are backed up first; the others are not. The exceptions: `~/.ssh/config` is managed with
  `blockinfile`, so only the delimited block is touched; the iTerm2 profile is
  written only when it does not exist yet; and the JSON files below are
  merged.
- **`claude`: `settings.json` and `.claude.json` are merged, not
  replaced**, because Claude Code rewrites both at runtime. Keys you name win
  and keys you drop from the variables stay in the file. **A list you name
  replaces the existing one**, so a `permissions.allow` in
  `claude_settings` resets the allow list on every run and drops
  anything approved interactively since. MCP servers are a read-modify-write
  of the whole state file: run with no Claude Code session open, or a live
  session may save its in-memory copy over the change.
- **`claude` installs with Anthropic's native installer, as the user.** A
  `stable`/`latest` `claude_version` installs once and leaves updates to Claude
  Code; an exact version is reinstalled whenever it drifts, so pair it with
  `DISABLE_AUTOUPDATER`.
- **`packages_docker_config` is deep-merged over `~/.docker/config.json`**,
  keeping the keys Docker Desktop writes there, and the file is set to `0600`.
  It carries `auths`, so supply it from a vault. Those tasks are
  `no_log: true`, as is the `git_config` loop, since a signing key is usually
  set there.
- **The VS Code `settings.json` is deep-merged**: the editor's file, then the
  role's base settings, then `packages_vscode_settings`. Settings changed in
  the editor survive unless named; a file with comments fails to parse.
- **`dock` is slow by design.** Every dockutil write restarts the Dock, and the
  role waits `dock_apply_timeout` (15s) after each change, because a rapid
  sequence of writes loses changes. Items already in place cost nothing.
- **Homebrew and Oh My Zsh are cloned from a git branch, not a release**
  (`master` by default), and only on the first run: `update: false` leaves an
  existing checkout alone. Homebrew itself is updated only when
  `packages_brew_upgrade` is set; Oh My Zsh by its own auto-updater, which the
  managed `.zshrc` runs every 3 days, or by `ohmyzsh_force_reinstall`.
- **Dock labels are localised.** `dock_items_remove` matches what the Dock
  displays, so the English names will not match on a non-English system.

## 🧪 Testing

Every role has a molecule scenario under `extensions/molecule/<role>/`, run in CI on
the GitHub-hosted macOS 27 runner (`xcode-27`, arm64). Each scenario
converges its role on the runner itself, an ephemeral VM, with the test values in its
`vars/main.yml`, then runs idempotence (any `changed` fails) and verify, which reads the
result back: `brew list`, `git config`, `.zshrc`, `dockutil --find`, `defaults read`.

molecule does not run locally: a scenario converges the machine it runs on, so
`utils/playbooks/guard.yml` stops any run outside a GitHub-hosted runner before a
role task executes.

CI runs the scenarios whose role changed in a pull request or a push to `main`, and all
of them when shared test files change, on the Monday schedule and on a manual run. Not
covered: the Homebrew install itself (runners ship with Homebrew), VS Code extensions
and settings, the Docker config, `packages_brew_upgrade`, and Intel Macs.

`task lint` runs `ansible-lint` and `yamllint`, `task test` the unit tests and `task
build` produces the collection tarball.

Check-mode support is per-role; see the `## Check mode` section of each role's
README for what a check run does and does not cover.

## 📄 License

GPL-3.0-only. See [LICENSE](LICENSE).

## 🙏 Acknowledgments

- [Homebrew](https://brew.sh/) — macOS package manager
- [Oh My Zsh](https://ohmyz.sh/) — zsh framework
- [Starship](https://starship.rs/) — shell prompt
- [dockutil](https://github.com/kcrawford/dockutil) — Dock management
