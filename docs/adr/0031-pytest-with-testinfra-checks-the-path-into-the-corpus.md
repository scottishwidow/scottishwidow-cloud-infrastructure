# 31. pytest with testinfra checks the path into the Corpus

Date: 2026-12-19

## Status

Accepted

## Context

The Honeynet `verify.yml` checks the deployed Honeynet with Ansible plays. Ansible
works well for a check that reads one state on a host and asserts on it.

The check of the path from the Sensor to the Corpus is an end-to-end check. It
gets a Corpus session, writes probe objects, cuts Vector off from the object
store, sends a canary and waits for it in the Corpus. In a play, this check had
these problems:

- All results went into one `assert` with 16 conditions and one combined
  failure message. A failure did not show which condition failed.
- When the Sensor session failed, two conditions used a default `rc` and
  reported the wrong cause.
- The removal of the probe objects was not in an `always` block, so a failure
  could leave them in the Corpus.
- One check could not run alone.

Four options were examined:

- **Goss.** It checks the state of one host. It cannot get a Corpus session,
  write to S3 or wait for an object.
- **InSpec.** It needs a Ruby toolchain and has a commercial license for newer
  versions.
- **Atmos `type: test`.** Its checks are shell or HTTP assertions. Probe cleanup
  and deadline loops would stay in shell.
- **pytest with pytest-testinfra.** testinfra reads the same Ansible inventory
  and `ansible.cfg`. pytest gives one named test for each check, fixtures with
  teardown, and selection of one test with `-k`.

## Decision

- **A mixed model.** Ansible keeps the checks that need a host connection and
  assert on one host state. pytest with testinfra runs the end-to-end checks into
  the Corpus.
- **The pytest project is in the Honeynet Ansible directory.** It is a uv project
  that is not a package. pytest runs from that directory, so testinfra finds
  `ansible.cfg` and `.known_hosts`.
- **pytest reads the values and does not copy them.** It reads the inventory
  variables through testinfra, and the role defaults and `group_vars` through
  PyYAML.
- **Each probe is a fixture with teardown.** A failure or a timeout removes the
  probe objects, the nftables cut-off table and the scratch certificate.
- **The `verify` workflow runs both.** It runs `verify.yml`, then pytest.
- **The other plays move when they next need a change.** The Hunt `verify.yml`
  stays in Ansible.

## Consequences

- The workstation needs uv. The uv project pins its own `ansible-core` for
  testinfra only. `ansible-playbook` keeps the workstation Ansible.
- Each check has its own failure message and can run alone with
  `uv run --locked pytest -k <name>`.
- Checks of one Honeynet are in two tools until all plays move.
- The rules for these tests are in the `live-tests` skill in
  `.claude/skills/live-tests/`.
