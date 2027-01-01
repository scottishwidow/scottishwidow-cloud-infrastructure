---
name: live-tests
description: "Rules for pytest tests that check live infrastructure: real hosts through pytest-testinfra and an Ansible inventory, or real AWS resources through boto3. Use when you write, change or review such tests, or set up their uv project."
---

# Live tests

A live test checks a real, deployed system. It connects to real hosts, writes real probe objects and waits for real events. A failure leaves state behind and can print credentials, so these rules are stricter than the rules for unit tests.

Each rule links to the primary source that backs it. When a rule and a source disagree, the source wins: fix the rule.

## Project

1. Make the test directory a non-package uv project: `[tool.uv] package = false` in `pyproject.toml`. [uv: package](https://docs.astral.sh/uv/reference/settings/#package)
2. Pin each dependency to an exact version (`==X.Y.Z`) and commit `uv.lock`, as `SECURITY.md` requires. [uv: the lockfile](https://docs.astral.sh/uv/concepts/projects/layout/#the-lockfile)
3. Run tests with `uv run --locked pytest ...`. `--locked` stops with an error when `uv.lock` is out of date. `--frozen` skips that check, so use `--locked` only. [uv: run --locked](https://docs.astral.sh/uv/reference/cli/#uv-run--locked), [uv: sync --frozen](https://docs.astral.sh/uv/reference/cli/#uv-sync--frozen)
4. Put `ansible-core` in the same uv project when tests use testinfra with an Ansible inventory. testinfra runs `ansible-inventory` as a subprocess, so it must be on `PATH`, and `uv run` puts the project environment first on `PATH`. Set `requires-python` to a range that the pinned `ansible-core` accepts. [testinfra: ansible_runner.py](https://github.com/pytest-dev/pytest-testinfra/blob/10.2.2/testinfra/utils/ansible_runner.py#L52-L62)

## pytest configuration

5. Configure pytest only in `pyproject.toml`, under the native `[tool.pytest]` table (pytest 9.0 and later). pytest uses the first configuration file it finds and never merges files, and `[tool.pytest]` and `[tool.pytest.ini_options]` cannot both exist. [pytest: pyproject.toml](https://docs.pytest.org/en/stable/reference/customize.html#pyproject-toml), [pytest: finding the rootdir](https://docs.pytest.org/en/stable/reference/customize.html#finding-the-rootdir)
6. Set `strict = true`. It turns on `strict_config`, `strict_markers`, `strict_xfail` and `strict_parametrization_ids`. The pytest docs allow it only with a pinned pytest, which rule 2 gives. [pytest: strict](https://docs.pytest.org/en/stable/reference/reference.html#confval-strict)
7. Set `testpaths = ["tests"]` and put `"--import-mode=importlib"` in `addopts`. [pytest: test layout](https://docs.pytest.org/en/stable/explanation/goodpractices.html#choosing-a-test-layout)
8. Register each custom marker in `markers`, with a description after the colon. [pytest: registering marks](https://docs.pytest.org/en/stable/how-to/mark.html#registering-marks)
9. Put shared fixtures in `tests/conftest.py`. [pytest: conftest.py](https://docs.pytest.org/en/stable/reference/fixtures.html#conftest-py-sharing-fixtures-across-multiple-files)

## Test shape

10. Give each test one check, and name it for the behaviour it proves, so that `pytest -k <name>` selects exactly that check. `-k` is a case-insensitive substring match on test, module and class names. [pytest: -k](https://docs.pytest.org/en/stable/example/markers.html#using-k-expr-to-select-tests-based-on-their-name)
11. Make each test pass when it is the only test selected. pytest orders fixtures only by scope, dependencies and autouse, never by the order tests appear, so a test gets its preconditions from fixtures, not from an earlier test. [pytest: fixture instantiation order](https://docs.pytest.org/en/stable/reference/fixtures.html#fixture-instantiation-order)
12. Use `session` or `module` scope only for read-only objects: boto3 clients, inventory data, the testinfra `host`. Use `function` scope for probe keys, unique IDs and other per-test data. pytest keeps one instance of a fixture for its whole scope. One exception: when several tests wait for the same slow delivery, put all their probes in one `module`-scoped fixture, and make the first slow test request it. The tests then share one wait, and each test still passes alone. Keep these tests in one module. [pytest: fixture scopes](https://docs.pytest.org/en/stable/how-to/fixtures.html#fixture-scopes)

## Probes and cleanup

A probe is an object a test creates on the live system (an S3 object, a file, a log line) to prove a path works. Each probe gets cleaned up, also when the test fails.

13. Create each probe in a yield fixture that makes exactly one change and removes it after `yield`. pytest runs teardown after a failed test, but it skips the teardown of a fixture that raised before its `yield`, so two changes before one `yield` can leave the first one behind. [pytest: safe fixture structure](https://docs.pytest.org/en/stable/how-to/fixtures.html#safe-fixture-structure), [pytest: errors in yield fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html#handling-errors-for-yield-fixture), [pytest: runner.py](https://github.com/pytest-dev/pytest/blob/9.2.0/src/_pytest/runner.py#L131-L144)
14. When a test needs several probes, use a factory fixture: it records each probe it creates and removes all of them after `yield`. [pytest: factories as fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html#factories-as-fixtures)
15. Call `request.addfinalizer` only after the change it undoes has succeeded. [pytest: adding finalizers directly](https://docs.pytest.org/en/stable/how-to/fixtures.html#adding-finalizers-directly)
16. Give each probe a unique name per run (for example a UUID), so that a probe left by a killed run cannot satisfy a later run. This rule has no external source: it follows from rule 21.

## Waiting

17. Wait for an asynchronous result with a deadline loop: `deadline = time.monotonic() + timeout`, check, return on success, sleep a fixed interval, and call `pytest.fail("<message>")` after the deadline. `time.monotonic()` does not move when the system clock changes. [Python: time.monotonic](https://docs.python.org/3/library/time.html#time.monotonic), [pytest: pytest.fail](https://docs.pytest.org/en/stable/reference/reference.html#pytest-fail)
18. Poll only for a pipeline that delivers asynchronously. S3 object PUT, GET, LIST and DELETE have strong read-after-write consistency, so S3 itself needs no wait or retry. [AWS: S3 consistency model](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html#ConsistencyModel)
19. Use the boto3 `object_exists` waiter only when you know the exact key, and always pass `WaiterConfig={"Delay": ..., "MaxAttempts": ...}`. The defaults are 5 s and 20 attempts. [boto3: ObjectExists](https://boto3.amazonaws.com/v1/documentation/api/latest/reference/services/s3/waiter/ObjectExists.html)
20. Set boto3 retries with `Config(retries={"mode": "standard", "total_max_attempts": N})`. In `Config`, `max_attempts` does not count the first request, and `total_max_attempts` does. `adaptive` mode is experimental. [boto3: retries](https://boto3.amazonaws.com/v1/documentation/api/latest/guide/retries.html#available-configuration-options)
21. Give each live test an upper time limit with pytest-timeout, and set `timeout_method = "signal"`. The `signal` method fails the test and keeps teardown. The `thread` method kills the process, so no teardown runs and no probe is removed. Make the limit larger than the longest deadline in the test. [pytest-timeout: README](https://github.com/pytest-dev/pytest-timeout/blob/2.4.0/README.rst)

## Secrets

A failure report shows more than the failed line, and the JUnit XML file holds the same text as the terminal.

22. Keep secrets out of test arguments, fixture values, parametrize values, locals and `assert` expressions. On failure, pytest prints the `repr` of each test argument (default `--tb=auto`), each assert subexpression, and each local with `-l`. A parametrize string becomes part of the test ID in the output, in `.pytest_cache` and in JUnit XML. [pytest: code.py repr_args](https://github.com/pytest-dev/pytest/blob/9.2.0/src/_pytest/_code/code.py#L931-L940), [pytest: assert introspection](https://docs.pytest.org/en/stable/how-to/assert.html#asserting-with-the-assert-statement), [pytest: python.py idval](https://github.com/pytest-dev/pytest/blob/9.2.0/src/_pytest/python.py#L1101-L1120)
23. Keep `-l` and `--showlocals` out of `addopts`. Give an object that must carry a secret a `__repr__` that masks it. Set `__tracebackhide__ = True` in helpers that handle credentials. [pytest: -l](https://docs.pytest.org/en/stable/reference/reference.html#cmdoption-l), [pytest: assertion helpers](https://docs.pytest.org/en/stable/example/simple.html#writing-well-integrated-assertion-helpers)
24. For a command whose command line, stdout or stderr can hold a secret, use `host.run` and assert on `rc` with your own message. `host.check_output` and `host.run_expect` put the full command, stdout and stderr in their error. [testinfra: host.py](https://github.com/pytest-dev/pytest-testinfra/blob/10.2.2/testinfra/host.py#L100-L131)
25. When you write JUnit XML, keep `junit_logging = "no"` and keep secrets out of `record_property`. The `<failure>` element always holds the full traceback. [pytest: junitxml.py](https://github.com/pytest-dev/pytest/blob/9.2.0/src/_pytest/junitxml.py#L238-L252)

## testinfra and the Ansible inventory

testinfra reads `ansible.cfg` with its own parser, not with Ansible. It reads less than Ansible does.

26. Select hosts with `--hosts=ansible://<pattern>`. The pattern matches inventory group and host names. [testinfra: Ansible backend](https://testinfra.readthedocs.io/en/latest/backends.html#ansible)
27. Run pytest from the Ansible directory, or set `ANSIBLE_CONFIG`. testinfra looks for `ansible.cfg` in the current directory, and relative paths in `ssh_args` resolve against it. [testinfra: ansible_runner.py](https://github.com/pytest-dev/pytest-testinfra/blob/10.2.2/testinfra/utils/ansible_runner.py#L31-L46)
28. Give the SSH key explicitly: `--ssh-identity-file`, or `ansible_ssh_private_key_file` in the inventory. testinfra ignores `[defaults] private_key_file`. [testinfra: ansible_runner.py](https://github.com/pytest-dev/pytest-testinfra/blob/10.2.2/testinfra/utils/ansible_runner.py#L159-L180)
29. Expect `sudo` on every command when `ansible.cfg` sets `become` to any non-empty value: testinfra reads it as a string, so even `become = False` turns sudo on. Only passwordless `sudo` works. [testinfra: ansible_runner.py](https://github.com/pytest-dev/pytest-testinfra/blob/10.2.2/testinfra/utils/ansible_runner.py#L140-L168), [testinfra: base.py](https://github.com/pytest-dev/pytest-testinfra/blob/10.2.2/testinfra/backend/base.py#L210-L218)
30. Pass values to `host.run("cmd %s", value)` as separate arguments, so that testinfra quotes them. [testinfra: host.py](https://github.com/pytest-dev/pytest-testinfra/blob/10.2.2/testinfra/host.py#L69-L98)
31. Use `host.ansible(...)` only for read-only checks, in its default check mode. [testinfra: modules/ansible.py](https://github.com/pytest-dev/pytest-testinfra/blob/10.2.2/testinfra/modules/ansible.py#L48-L115)

## Done

The work is done when all of these are true:

- `uv lock --check` passes.
- `uv run --locked pytest --collect-only -q` lists each test with no warning.
- Each new or changed test passes when it runs alone with `uv run --locked pytest -k <name>`.
- Each new or changed check fails when the behaviour it checks is broken. Prove it once, for example with a wrong expected value, then revert.
- After a failed run, no probe is left on the live system.
