# Plan: secrets reach tools without passing through a Claude Code session

Tier: feature. Spec: `spec.md` in this folder.

## Tasks

Tests come first in every task and must fail for the expected reason before the code is written.

1. **Command: profile loading and refusals.**
   - Files: `roles/vault_run/files/vault-run`, `tests/unit/test_vault_run.py`.
   - Loads the configuration, checks its owner and mode, checks the profile and the arguments.
   - Tests: unknown profile, bad key, relative program path, arguments not allowed, file writable by
     others. Each gives one line and a non-zero code, and starts nothing.
   - Done when: these tests pass with `/usr/bin/python3` (3.9) and the newest local Python.

2. **Command: Vault read and delivery.**
   - Same files, plus a fake Vault client created by the tests.
   - Clean environment, working directory, `env` and `file` delivery, removal of temporary files,
     15 second limit.
   - Tests: a hostile `VAULT_ADDR` and `UV_INDEX_URL` in the caller are ignored; no login, missing
     entry and missing field are refused; the secret is in no argument and no message.
   - Done when: these tests pass.

3. **Command: output and process handling.**
   - Masking of the plain, base64 and URL-encoded forms, `pass` mode, exit code, signals.
   - Tests: a secret split across two writes, a secret at the end of the output, unrelated output
     arrives without delay, a two-way line exchange in `pass` mode, `SIGTERM` reaches the program and
     temporary files are gone.
   - Done when: these tests pass.

4. **Role.**
   - Files: `roles/vault_run/{defaults,tasks,meta,templates}`, `tests/unit/test_vault_run_role.py`.
   - Validates profiles, then installs the command (`0755`) and the configuration (`0644`), both
     owned by `root:wheel`. No profiles: does nothing.
   - Done when: the tests pass and `ansible-lint` reports no failure.

5. **Molecule scenario.**
   - Files: `extensions/molecule/vault_run/`.
   - A fake Vault client, one masked profile, one `pass` profile. Checks owner, modes, a masked run
     and idempotence.
   - Done when: `--syntax-check` passes locally. The real run is in GitHub Actions, after a push.

6. **Docs and version.**
   - Files: `roles/vault_run/README.md`, `README.md`, `CHANGELOG.md`, `galaxy.yml`.
   - Includes an MCP example, a CLI example and every limit from the spec.
   - Version 3.2.0. If the policy change is not merged first, the version and changelog are settled
     when this branch is rebased.

## Verification

In parallel, from the collection root:

- `task test`
- the command's tests again with `/usr/bin/python3`
- `ansible-lint`
- `yamllint` on tracked files

Then `pre-commit run --all-files` on its own, a self-review against `spec.md`, and an independent
code and security review, because the change handles secrets.

## Deviations

- 2026-12-22: tasks 1 to 3 are one commit, because they are one file and its tests.
- 2026-12-22: `{NAME}` in the fixed command is replaced by the path of a `file` secret, for programs
  that take a file only as an argument.
- 2026-12-22: the role refuses `/usr/local` directories that root does not own, because a session
  could then replace the command.
- 2026-12-22, after review: masking also covers trimmed values, single lines of a key, more JSON and
  URL spellings, and secrets that overlap in the output.
- 2026-12-22, after review: Ctrl-C reaches the program once, a signal during the start is not lost,
  ignored signals stay ignored, and background children no longer hold the command.
- 2026-12-22, after review: output to a descriptor that does not block is complete, and unexpected
  errors give one line without a traceback.
- 2026-12-22, after review: `vault-run --check <file>` was added, and the role validates profiles
  with it before it installs them.
- 2026-12-22, after review, accepted and documented: configuration files in the home directory are
  read by the program, and `DEVELOPER_DIR` can replace the interpreter.
- 2026-12-22: the command and the role are named `vault-run` and `vault_run`. They were `with-secret`
  and `with_secret` when the spec and this plan were approved, a name that did not say what it does.
  The variables for the Vault address and client are `vault_run_address` and `vault_run_client_path`.
