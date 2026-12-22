# `flyoverhead.macos.vault_run`

Installs `vault-run`, a command that reads a secret from HashiCorp Vault, gives it to one program
and masks it in the program's output. It is made for AI coding agents such as Claude Code: the agent
can use a tool that needs a secret, and the secret stays out of the agent's session.

```sh
vault-run <profile> [arguments]
vault-run --check <file>
```

`--check` validates a configuration file; the role uses it before it installs one.

## Role variables

| Variable | Description | Example |
| :--- | :--- | :--- |
| `vault_run_address` | Vault address. Required when there are profiles | `https://vault.example.com` |
| `vault_run_client_path` | Vault client, as an absolute path | `/opt/homebrew/bin/vault` |
| `vault_run_profiles` | Profiles by name. Empty means the role does nothing | See below |

### Profile keys

| Key | Default | Description |
| :--- | :--- | :--- |
| `command` | required | Program and fixed arguments, as a list. The program is an absolute path |
| `mount`, `path` | required | Mount and entry of a Vault KV version 2 engine |
| `secrets` | required | List of secrets, see below |
| `env` | `{}` | Fixed variables that are not secret |
| `arguments` | `false` | Accept extra arguments from the caller |
| `output` | `mask` | `mask` filters the output, `pass` leaves it untouched |
| `directory` | the user's home | Working directory of the program |

Each secret has a `field` of the Vault entry and one way to deliver it:

- `env: NAME` puts the value in a variable.
- `file: NAME` writes the value to a temporary file and puts its path in a variable. `{NAME}` as a
  whole argument in `command` is replaced by the path too.

`mask: false` marks a value that is not secret, such as a user name.

Profiles are templated by Ansible, so `{{`, `{%` and `{#` in a value, for example the shell's
`${#NAME}`, need `!unsafe`.

## Examples

A command-line tool:

```yaml
vault_run_profiles:
  vsphere:
    command: [/opt/homebrew/bin/govc, about]
    mount: kv
    path: me/vsphere
    secrets:
      - field: username
        env: GOVC_USERNAME
        mask: false
      - field: password
        env: GOVC_PASSWORD
    env:
      GOVC_URL: https://vcenter.example.com
```

An MCP server, started by Claude Code through the `claude` role:

```yaml
vault_run_profiles:
  tickets:
    command: [/opt/homebrew/bin/uvx, tickets-mcp==1.2.3]
    mount: kv
    path: me/tickets
    secrets:
      - field: token
        env: TICKETS_TOKEN
    env:
      TICKETS_URL: https://tickets.example.com
    output: pass

claude_mcp_servers:
  tickets:
    type: stdio
    command: /usr/local/bin/vault-run
    args: [tickets]
```

## Behaviour worth knowing before the first run

- **Log in first.** The command uses the token file that `vault login` writes, `~/.vault-token`. It
  ignores `VAULT_TOKEN`. Without a valid login it stops with one line and code 125. An MCP server
  reads its secret once, when it starts, so a login that expires later does not stop it.
- **Nothing is inherited.** The program gets `HOME`, `USER`, `LOGNAME`, `LANG`, `TMPDIR`, a fixed
  `PATH` and what the profile sets. A tool that needs a proxy or a certificate variable needs it
  under `env`.
- **The files belong to root.** `/usr/local/bin/vault-run` and `/usr/local/etc/vault-run.json`
  cannot be changed by the user, so an agent cannot aim a profile at another secret. The role stops
  if `/usr/local`, or its `bin` or `etc`, does not belong to root, as with Homebrew on Intel.
- **Masking covers** the value without surrounding spaces, and each line of a value with several
  lines, such as a private key. Each is also masked in base64, also inside a longer text such as
  `user:token`, and in the URL and JSON forms that common programs write. A value shorter than 8
  characters is refused, unless it has `mask: false`.
- **Signals** go to the program. Ctrl-C in a terminal reaches it once.
- **Background processes** that a masked program leaves behind lose their output one second after
  they and the program are quiet.
- **Removing a profile** from the variable removes it from the file. With no profiles left, the role
  does nothing and both files stay.

## Limits

This prevents accidental exposure. It is not a security boundary against a hostile program.

- **`pass` is not masked.** Use it only where output must stay unchanged, as for MCP servers.
- **`ps eww` shows the variables** of a running program to other processes of the same user. Prefer
  `file` where the program supports it.
- **Programs in user-writable directories**, such as `/opt/homebrew`, can be replaced by the user's
  processes. Pin versions.
- **`arguments: true` is a risk.** A caller that can choose the server a program connects to can send
  the secret there.
- **The agent can still run `vault` itself.** Deny that in the agent's own settings, for example with
  `Bash(vault kv get *)`.
- **Files in the home directory are still read**, for example `~/.config/uv/uv.toml` or `~/.npmrc`.
  The agent can write them, and they can redirect a package runner. Prefer an installed program.
- **`DEVELOPER_DIR` can replace the interpreter**, because `/usr/bin/python3` is Apple's launcher.
  This gives the caller nothing that calling `vault` itself does not.
- **Other encodings are not masked**, for example hexadecimal, base64 broken into lines, compressed
  or reversed text.
- **After a `SIGKILL`** the temporary file stays, readable by its owner only, until macOS cleans up.

## Check mode

`--check --diff` reports drift in both files. Profiles hold no secret values, so the diff is safe.
