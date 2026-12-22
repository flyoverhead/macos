# Spec: secrets reach tools without passing through a Claude Code session

Intent: `intent.md` in this folder.

## Approach

A new role, `vault_run`, installs one command and one configuration file, both owned by root:

- `/usr/local/bin/vault-run <profile> [arguments]`
- `/usr/local/etc/vault-run.json`

A profile names the Vault entry, the program with its fixed arguments, and how the program receives
each secret. The caller picks a profile and nothing else. Root ownership matters: a Claude Code
session runs as the user, so it cannot point a profile at another secret or program.

The command is one Python file that uses only the standard library and runs with
`/usr/bin/python3 -I`. It stays the parent of the program, passes signals on, and returns its exit
code.

Rejected:

- **A shell script.** Masking a value split across two reads is error-prone in shell.
- **The caller names the Vault path and the program.** Then `-- env` prints any secret.
- **A configuration file in the user's home.** The session could edit it.
- **Tokens in environment variables of the login shell.** Every process of the session gets them.
- **A new option in the `claude` role.** The command is useful without Claude Code, and
  `claude_mcp_servers` can already start it.

## Interfaces

Role variables:

| Variable | Type | Default | Meaning |
|---|---|---|---|
| `vault_run_address` | string | `''` | Vault address. Required when there are profiles |
| `vault_run_client_path` | path | `/opt/homebrew/bin/vault` | Vault client |
| `vault_run_profiles` | dict | `{}` | Profiles by name. Empty: the role does nothing |

Profile keys:

| Key | Default | Meaning |
|---|---|---|
| `command` | required | Program and fixed arguments, as a list. The program is an absolute path |
| `mount`, `path` | required | Vault KV version 2 mount and entry |
| `secrets` | required | List of `field` plus either `env` (variable name) or `file` (variable that gets the path of a temporary file). `mask: false` marks a value that is not secret, such as a user name |
| `env` | `{}` | Fixed variables that are not secret |
| `arguments` | `false` | Accept extra arguments from the caller |
| `output` | `mask` | `mask` filters the program's output. `pass` leaves it untouched, for MCP servers |
| `directory` | the user's home | Working directory of the program |

## Behaviour

- **Environment:** the program gets `HOME`, `USER`, `LOGNAME`, `LANG`, `TMPDIR`, a fixed `PATH`, and
  what the profile sets. Nothing else is inherited. So a session cannot redirect Vault with
  `VAULT_ADDR`, or a package runner with an index variable.
- **Working directory:** the user's home, so a `uv.toml` in the current project cannot change what
  is started.
- **Masking:** the value, its base64 form and its URL-encoded form are replaced in standard output
  and error. Only text that could be the start of a secret is held back, so output is not delayed.
  A value shorter than 8 characters is refused in this mode, unless it has `mask: false`.
- **`pass` mode:** standard input, output and error are handed over directly. MCP traffic is
  unchanged and **not masked**.
- **Temporary files:** mode `0600` in a new `0700` directory, removed when the program ends or the
  command gets a signal. After a `SIGKILL` they stay until the system cleans the directory.
- **Failures:** no login, a missing entry, a missing field, an unknown profile, arguments where none
  are allowed, or a configuration that others can write. Each gives one line on standard error and
  a non-zero code, and the program is not started. The Vault call ends after 15 seconds.
- **Check mode and idempotence:** the role copies two files and validates profiles first.

Security-relevant choices for the reviewer: root-owned files in `/usr/local`, extra arguments off by
default, and no masking for MCP servers.

## Limits

- **`ps eww` shows the environment** of a running program to every process of the same user. Tested
  on macOS with a Homebrew binary: visible. This is no worse than today, and prefer `file` where the
  program supports it.
- **The programs live in user-writable directories** such as `/opt/homebrew`. A session that
  replaces one gets its secret.
- **`arguments: true`** lets the caller choose where a program connects, and so where it sends the
  secret. The documentation warns about it.
- **The session can still call `vault` itself.** Deny rules cover that, not this command.

## Rollback

Restore the previous MCP definitions, then remove the two files. Nothing else is changed.

## Testing

- Unit tests run the command against a fake Vault client and fake programs: each delivery form, each
  failure, exit code, signals, clean environment, a secret split across writes, encoded forms, no
  delay for unrelated output, an unchanged two-way exchange in `pass` mode, temporary file removal.
- No test needs Vault or a real token.
- A molecule scenario installs the role with a fake Vault client and checks owner, modes and one run.
- Gates: `task test`, `ansible-lint`, `yamllint`, `pre-commit`.

## Out of scope

- Moving a real machine's MCP servers, which happens in the private inventory after release.
- Vault login and token renewal.
- Turning the sandbox on.
