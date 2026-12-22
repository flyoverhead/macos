# Intent: secrets reach tools without passing through a Claude Code session

## Problem

Tools that Claude Code starts need credentials. Today these come from places a session can read:
MCP server tokens in plain text in Claude Code's state file, and secrets printed by a `vault`
command or exported in the shell. Whatever a session reads also ends up in its transcript.

Deny rules alone would block the reads, but also the work that needs the secret.

## Outcome

- A command fetches a secret from Vault and gives it to one program. The session sees only that
  program's output.
- Which secret goes to which program is fixed in configuration. Claude cannot choose either.
- Secret values never appear in arguments, in the state file or in the command's own messages.
- If a program prints its secret, the value is masked in the output.
- MCP servers get their tokens this way, and the state file holds none.
- With no valid Vault login, the command fails at once with a message that says how to log in.

## Affected

- The `macos` collection: the wrapper, its configuration, tests and documentation.
- Playbooks that define MCP servers with inline tokens: they move to the wrapper.
- Users: they need a Vault login before they start Claude Code.

## Constraints

- Opt-in: nothing changes for a playbook that does not configure it.
- MCP servers talk over stdin and stdout for a whole session. Their traffic must pass unchanged and
  without delay.
- No Vault path, address or token from a real machine in this repository.
- It prevents accidental exposure. It cannot stop a program that deliberately encodes its secret,
  and the documentation says so.

## Open questions

- None that block the design.

## Links

- `docs/changes/2026-12-22-claude-security-policy/`: the deny rules this change completes.
