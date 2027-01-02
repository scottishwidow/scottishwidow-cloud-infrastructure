import time

import pytest


def poll(check, timeout, interval, failure_message):
    __tracebackhide__ = True
    deadline = time.monotonic() + timeout
    while True:
        result = check()
        if result:
            return result
        if time.monotonic() >= deadline:
            pytest.fail(failure_message() if callable(failure_message) else failure_message)
        time.sleep(interval)
