# Spec: one Claude Code security policy for several config directories

Intent: `intent.md` in this folder.

## Approach

Two new variables: the policy, and the list of `settings.json` files it applies to. The existing
settings block becomes a loop over target files. Each file is read, merged in memory once and
written once:

1. start from the file's current content;
2. for the role's own `settings.json` only, merge `claude_settings` as today (lists replace);
3. for files in `claude_policy_paths`, merge `claude_policy` (lists combine).

Lists combine with Ansible's `list_merge='prepend_rp'`: policy entries first, then the file's own
entries, without duplicates.

Rejected:

- **A second task that writes the policy after `claude_settings`.** Both would own
  `permissions.deny` in the same file, so every run would report two changes.
- **`list_merge='append_rp'`.** Claude Code appends rules approved in a session to the end of a
  list. Policy entries would then move behind them, and the next run would report a change.
- **A list of full role configurations, one per directory.** It repeats the policy per entry,
  which is the problem being solved.
- **A system-wide managed settings file.** It would also stop projects from loosening the policy,
  but it is a root-owned file with its own precedence rules. The policy variable can be reused
  for it later.

## Interfaces

| Variable | Type | Default | Meaning |
|---|---|---|---|
| `claude_policy` | dict | `{}` | Settings merged into every file in `claude_policy_paths`. Scalars win, lists combine. Empty: no policy |
| `claude_policy_paths` | list of paths | `['{{ claude_config_path }}/settings.json']` | User-owned `settings.json` files that receive the policy |

Changed default with a security effect: `claude_config_path` is created and kept at `0700`
instead of `0755`. So is the parent directory of every file in `claude_policy_paths`.

## Behaviour

- **Unset variables:** `settings.json` content is the same as before. Only the directory mode
  changes.
- **Precedence:** the policy is merged last, so it wins over `claude_settings` for scalars.
- **Allow rules:** a file's own allow rules stay. Claude Code gives deny rules precedence.
- **Missing file or directory:** both are created. A profile that is not used yet starts with the
  policy.
- **Removing a policy entry** from the variable does not remove it from the files. This matches how
  removed keys already behave, and the README will say so. In the role's own `settings.json`, a list
  that `claude_settings` also names is rebuilt on each run, so there the entry does disappear.
- **Idempotence:** files are compared as data and written only on a difference.
- **Check mode:** `--check --diff` shows the drift for each file and writes nothing.
- **Invalid JSON in a target:** the task fails for that file and leaves it unchanged.
- **Scope of paths:** absolute paths in a directory below `claude_user_home`, and no symlinks.
  Anything else stops the run, so the policy never lands in another place without notice.

## Rollback

Pin the previous collection version and run the role. It restores mode `0755` on
`claude_config_path` only. Merged policy keys stay in the files until they are removed by hand.

## Testing

- Unit tests render the real task with Ansible's templating:
  - no policy gives the same output as today;
  - policy lists combine and the file's own entries survive;
  - a second run writes nothing, also after a rule was appended to the list;
  - `claude_settings` lists still replace, and the policy is added on top;
  - `claude_settings` does not reach the other files;
  - a missing file is created from the policy.
- A unit test asserts mode `0700`.
- The molecule `claude` scenario adds a second config directory with existing settings, then checks
  its content, the directory mode and idempotence. It runs in GitHub Actions only, because the
  guard blocks it on a workstation.
- Gates: `task lint`, `task test`, `pre-commit run --all-files`.

## Out of scope

- The policy content, which belongs to the private inventory.
- Turning the sandbox on. The variable can carry it after a pilot.
- The secret-fetching wrapper and tokenless MCP servers.
- System-wide managed settings.
