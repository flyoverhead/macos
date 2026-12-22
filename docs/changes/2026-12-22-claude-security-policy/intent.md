# Intent: one Claude Code security policy for several config directories

## Problem

A workstation can hold more than one Claude Code config directory, one per account. The `claude`
role manages a single `settings.json`, so deny rules and sandbox settings protect only that one.
The other directories start without them, and any session launched there can read local
credentials.

The role also sets the config directory to `0755`, while Claude Code keeps its state file, which
can hold tokens, at `0644`.

## Outcome

- The security policy is written once and applied to every `settings.json` in a list.
- Each file keeps its own model, plugins, allow rules and other settings.
- Policy deny and ask rules add to the rules a file already has. They never replace them.
- A second run reports no change.
- Config directories are readable by their owner only.

## Affected

- Role `claude`: variables, `config` tasks, README, unit tests, molecule scenario.
- Playbooks that use the role: no change needed unless they set the new variables.

## Constraints

- With the new variables unset, `settings.json` content is the same as today.
- `claude_settings` keeps its meaning: named keys win and named lists replace.
- No credential path, host name or token from a real machine in this repository. The policy
  itself lives in the private inventory.
- Check mode keeps reporting drift without writing.

## Open questions

- None. The secret-fetching wrapper and tokenless MCP servers are a separate change.
