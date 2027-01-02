import socket

import pytest
from polling import poll

CONNECT_TIMEOUT_SECONDS = 30
QUEUE_TIMEOUT_SECONDS = 180
QUEUE_POLL_SECONDS = 5
TIMED_OUT = 124

pytestmark = pytest.mark.timeout(400)


def start_suricata(host):
    result = host.run("systemctl start suricata.service")
    if result.rc != 0:
        pytest.fail(f"systemctl start suricata.service: {result.stderr.strip()}")
    poll(
        lambda: reads_queue_0(host),
        QUEUE_TIMEOUT_SECONDS,
        QUEUE_POLL_SECONDS,
        "Suricata does not read queue 0 after its start",
    )


def reads_queue_0(host):
    bindings = host.run("cat /proc/net/netfilter/nfnetlink_queue").stdout
    return any(line.split()[0] == "0" for line in bindings.splitlines() if line.strip())


@pytest.fixture
def suricata_stopped(host, ansible_vars):
    if ansible_vars["suricata_mode"] != "ips":
        pytest.skip("Suricata runs in IDS mode")
    result = host.run("systemctl stop suricata.service")
    if result.rc != 0:
        start_suricata(host)
        pytest.fail(f"systemctl stop suricata.service: {result.stderr.strip()}")
    yield
    start_suricata(host)


@pytest.mark.parametrize(
    ("port", "greeting"),
    [pytest.param(22, "SSH-2.0-", id="cowrie"), pytest.param(21, "220 ", id="opencanary")],
)
@pytest.mark.usefixtures("suricata_stopped")
def test_honeypot_answers_with_suricata_stopped(honeypot_address, port, greeting):
    with socket.create_connection((honeypot_address, port), CONNECT_TIMEOUT_SECONDS) as connection:
        assert connection.makefile("rb").readline().decode().startswith(greeting)


@pytest.mark.usefixtures("suricata_stopped")
def test_sinkhole_answers_with_suricata_stopped(honeypot, ansible_vars):
    result = honeypot.run(
        "curl --silent --show-error --max-time 20 %s",
        f"http://{ansible_vars['verify_internet_host']}/",
    )
    assert ansible_vars["sinkhole_marker"] in result.stdout, result.stderr


@pytest.mark.usefixtures("suricata_stopped")
def test_containment_holds_with_suricata_stopped(containment_drops, connect_to_internet):
    before = containment_drops()
    connection = connect_to_internet()
    after = containment_drops()
    assert connection.rc == TIMED_OUT, f"direct outbound connection: {connection}"
    assert after > before, f"Containment drops before={before} after={after}"
