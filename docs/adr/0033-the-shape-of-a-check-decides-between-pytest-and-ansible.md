# 33. The shape of a check decides between pytest and Ansible

Date: 2027-01-01

## Status

Accepted

## Context

[ADR-0038](./0038-pytest-with-testinfra-checks-the-path-into-the-corpus.md)
gives pytest the end-to-end checks into the Corpus. All other checks stay in
Ansible until they next need a change, and the Hunt `verify.yml` stays in
Ansible.

That boundary follows the target of a check, not its shape. Other plays have the
same problems that moved the first play to pytest:

- One `assert` holds up to 20 conditions, with one combined failure message.
- Inline Python in YAML parses logs, and no linter or formatter checks it.
- A play uses the traffic or the facts of an earlier play, so it cannot run
  alone.
- Waits run one after the other. Two checks that wait for the same delivery
  each pay the full wait.

A check that reads one state on one host has none of these problems.

## Decision

- **pytest runs a check that has one of these properties:** it sends a probe, it
  polls, it needs cleanup, it parses data in Python, or it combines results from
  more than one host.
- **Ansible runs a check that reads one state on one host** and asserts on it.
- **The rule applies to every `verify.yml`**, the Hunt included.
- **An existing check moves when it next needs a change.** A new check obeys the
  rule from the start.

## Consequences

- One play can split: its probes go to pytest, and its state checks stay in
  Ansible.
- Checks that wait for the same delivery can share one wait in pytest.
- pytest does not make a slow delivery faster. The wait depends on the system
  under test.
- testinfra has no native SSM backend. On the Hunt Host it starts the `ansible`
  command for each remote command, so a check with many remote commands is
  slower than the same play.
- The Hunt has no pytest project. The first Hunt check that moves must add one.
