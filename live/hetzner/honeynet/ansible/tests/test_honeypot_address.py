import ftplib
import http.client
import json
import re
import socket
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from polling import poll

TESTS_DIR = Path(__file__).resolve().parent
REMOTE_SCRIPTS = TESTS_DIR / "remote"
PROBES = TESTS_DIR.parent / "playbooks" / "files"
EVE_LOG = "/var/log/suricata/eve.json"
CONNECT_TIMEOUT_SECONDS = 20
CLOSED_PORT_TIMEOUT_SECONDS = 10
PEER_TIMEOUT_SECONDS = 5
LOG_TIMEOUT_SECONDS = 60
EVE_FLOW_TIMEOUT_SECONDS = 180
POLL_SECONDS = 5
TIMED_OUT = 124
PING_NO_REPLY = 1
COWRIE_PROMPT = re.compile(r"@([\w.-]+):\S*[#$]\s*$")
COWRIE_STOCK_IDENTITY = re.compile(r"svr04|phil|Debian GNU/Linux")
OPENCANARY_LOGTYPES = {2000, 3000, 8001, 9001, 18001}


def read_greeting(address, port):
    with socket.create_connection((address, port), CONNECT_TIMEOUT_SECONDS) as connection:
        return connection.makefile("rb").readline().decode().strip()


def run_probe(script, address, *arguments):
    completed = subprocess.run(
        [sys.executable, str(PROBES / script), "--host", address, *arguments],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert completed.returncode == 0, f"{script}: {completed.stderr.strip()}"
    return json.loads(completed.stdout)


def command_output(session):
    assert session.returncode == 0, f"Cowrie Telnet session: {session.stderr.strip()}"
    result = json.loads(session.stdout)
    assert result["command_completed"], f"no prompt after the command: {result['command_output']}"
    return result["command_output"]


def scan_host_keys(address):
    completed = subprocess.run(
        ["ssh-keyscan", "-T", str(CONNECT_TIMEOUT_SECONDS), "-p", "22", address],
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    keys = {
        tuple(line.split()[1:3])
        for line in completed.stdout.splitlines()
        if line and not line.startswith("#")
    }
    assert keys, f"no SSH host key on {address}: {completed.stderr.strip()}"
    return keys


def is_closed(address, port):
    try:
        socket.create_connection((address, port), CLOSED_PORT_TIMEOUT_SECONDS).close()
    except TimeoutError:
        return True
    except OSError:
        return False
    return False


def shared_values(values_by_honeypot):
    names_by_value = {}
    for name, values in values_by_honeypot.items():
        for value in values:
            names_by_value.setdefault(value, []).append(name)
    return {value: names for value, names in names_by_value.items() if len(names) > 1}


@pytest.fixture
def opencanary_login(ansible_vars):
    return (
        "--username",
        ansible_vars["verify_opencanary_username"],
        "--password",
        ansible_vars["verify_opencanary_password"],
    )


@pytest.fixture
def ftp_login_reply(honeypot_address, ansible_vars):
    def log_in():
        with ftplib.FTP(timeout=CONNECT_TIMEOUT_SECONDS) as ftp:
            ftp.connect(honeypot_address)
            with pytest.raises(ftplib.error_perm) as refused:
                ftp.login(
                    ansible_vars["verify_opencanary_username"],
                    ansible_vars["verify_opencanary_password"],
                )
        return str(refused.value)

    return log_in


@pytest.fixture
def get_sign_in_page(honeypot_address):
    def get():
        connection = http.client.HTTPConnection(
            honeypot_address, 80, timeout=CONNECT_TIMEOUT_SECONDS
        )
        try:
            connection.request("GET", "/index.html")
            response = connection.getresponse()
            return response.status, response.getheader("Server"), response.read().decode()
        finally:
            connection.close()

    return get


@pytest.fixture
def sent_after(honeypot):
    return datetime.fromtimestamp(int(honeypot.check_output("date +%s")), UTC)


@pytest.fixture
def canary_nonce():
    return f"verify-{uuid.uuid4().hex}"


@pytest.fixture
def canary(ansible_vars):
    return ansible_vars["suricata_canary_rules"]["alert"]


def test_every_honeypot_has_its_own_address(honeypot_addresses):
    shared = shared_values({name: {address} for name, address in honeypot_addresses.items()})
    assert shared == {}, f"Honeypot Addresses that lead to more than one Honeypot: {shared}"


def test_every_honeypot_has_its_own_ssh_host_keys(honeypot_addresses):
    shared = shared_values(
        {name: scan_host_keys(address) for name, address in honeypot_addresses.items()}
    )
    assert shared == {}, f"SSH host keys on more than one Honeypot: {shared}"


def test_every_honeypot_shows_its_own_hostname(honeypot_addresses, open_cowrie_session):
    hostnames = {}
    for name, address in honeypot_addresses.items():
        output = command_output(open_cowrie_session(address, "hostname"))
        prompt = COWRIE_PROMPT.search(output)
        assert prompt, f"no hostname in the Cowrie prompt of {name}: {output!r}"
        hostnames[name] = {prompt.group(1)}
    shared = shared_values(hostnames)
    assert shared == {}, f"hostnames on more than one Honeypot: {shared}"


def test_ssh_banner_is_from_persona(honeypot_address, honeypot_vars):
    assert read_greeting(honeypot_address, 22) == honeypot_vars["honeypot_release"]["ssh_version"]


def test_cowrie_negotiates_telnet_options(run_in_cowrie):
    session = run_in_cowrie("true")
    assert session.returncode == 0, f"Cowrie Telnet session: {session.stderr.strip()}"
    assert json.loads(session.stdout)["negotiation"].startswith("ff"), session.stdout


def test_cowrie_shows_persona(run_in_cowrie, honeypot_vars):
    output = command_output(
        run_in_cowrie(
            "uname -a; hostname; cat /etc/os-release /etc/passwd /proc/version /proc/meminfo"
        )
    )
    release, identity = honeypot_vars["honeypot_release"], honeypot_vars["honeypot_identity"]
    prompt = COWRIE_PROMPT.search(output)
    missing = {
        "hostname": not prompt or prompt.group(1) != identity["hostname"],
        "kernel": release["kernel_version"] not in output,
        "OS name": release["os_name"] not in output,
        "admin user": f"/home/{identity['admin_username']}:" not in output,
        "memory": f" {identity['memory_kb']['MemTotal']} kB" not in output,
    }
    assert [claim for claim, absent in missing.items() if absent] == [], output
    assert not COWRIE_STOCK_IDENTITY.search(output), output


def test_cowrie_refuses_password_not_on_list(run_in_cowrie, ansible_vars):
    session = run_in_cowrie(
        "true", password=ansible_vars["verify_cowrie_denied_password"], timeout=15
    )
    assert session.returncode != 0, "Cowrie accepted a password that is not on the list"
    assert "last read" in session.stderr, f"no login prompt: {session.stderr.strip()}"


@pytest.mark.timeout(240)
@pytest.mark.parametrize(
    "url_variable",
    [
        pytest.param("verify_cowrie_download_url", id="address"),
        pytest.param("verify_cowrie_hostname_download_url", id="hostname"),
    ],
)
def test_cowrie_download_comes_from_sinkhole(
    honeypot, honeypot_vars, run_in_cowrie, workstation_ip, sent_after, url_variable
):
    url = honeypot_vars[url_variable]
    output = command_output(run_in_cowrie(f"wget {url}; cat {url.rsplit('/', 1)[1]}"))
    assert honeypot_vars["sinkhole_marker"] in output, output
    assert "honeynet" not in output, output

    log_path = f"{honeypot_vars['cowrie_dir']}/var/log/cowrie/cowrie.json"
    script = (REMOTE_SCRIPTS / "cowrie_fetch.py").read_text()
    since = f"{sent_after:%Y-%m-%dT%H:%M:%S}"
    expected = {"cowrie.command.input", "cowrie.session.file_download"}

    def is_recorded():
        result = honeypot.run(
            "python3 -c %s %s %s %s %s", script, log_path, since, workstation_ip, url
        )
        return result.rc == 0 and set(json.loads(result.stdout)) == expected

    poll(
        is_recorded,
        LOG_TIMEOUT_SECONDS,
        POLL_SECONDS,
        f"{log_path} has no command and download of {url} from {workstation_ip}",
    )


def test_ftp_banner_is_from_persona(honeypot_address, honeypot_vars):
    banner = honeypot_vars["honeypot_release"]["ftp_banner"]
    assert read_greeting(honeypot_address, 21) == f"220 {banner}"


def test_ftp_refuses_login(ftp_login_reply):
    assert ftp_login_reply().startswith("530")


def test_http_sign_in_page_is_from_persona(get_sign_in_page, honeypot_vars):
    status, server, body = get_sign_in_page()
    assert (status, server) == (200, honeypot_vars["honeypot_release"]["http_banner"])
    assert "Network Storage" not in body


def test_mysql_shows_persona_and_refuses_login(honeypot_address, honeypot_vars, opencanary_login):
    reply = run_probe("opencanary_mysql_probe.py", honeypot_address, *opencanary_login)
    banner = honeypot_vars["honeypot_release"]["mysql_banner"]
    assert (reply["banner"], reply["error_code"]) == (banner, 1045)


def test_mssql_refuses_login(honeypot_address, opencanary_login):
    reply = run_probe("opencanary_mssql_probe.py", honeypot_address, *opencanary_login)
    assert reply["error_number"] == 18456, reply


def test_smb_port_answers_with_tcp_banner(honeypot_address, ansible_vars):
    reply = run_probe("opencanary_smb_probe.py", honeypot_address)
    assert reply["reply"] == ansible_vars["opencanary_smb_reply"]


@pytest.mark.timeout(240)
def test_opencanary_records_attacker_address(
    honeypot,
    honeypot_vars,
    honeypot_address,
    workstation_ip,
    sent_after,
    ftp_login_reply,
    get_sign_in_page,
    opencanary_login,
):
    ftp_login_reply()
    get_sign_in_page()
    run_probe("opencanary_mysql_probe.py", honeypot_address, *opencanary_login)
    run_probe("opencanary_mssql_probe.py", honeypot_address, *opencanary_login)
    run_probe("opencanary_smb_probe.py", honeypot_address)

    log_path = f"{honeypot_vars['opencanary_dir']}/var/opencanary.log"
    script = (REMOTE_SCRIPTS / "opencanary_logtypes.py").read_text()
    since = f"{sent_after:%Y-%m-%d %H:%M:%S}"

    def is_recorded():
        result = honeypot.run("python3 -c %s %s %s %s", script, log_path, since, workstation_ip)
        return result.rc == 0 and set(json.loads(result.stdout)) >= OPENCANARY_LOGTYPES

    poll(
        is_recorded,
        LOG_TIMEOUT_SECONDS,
        POLL_SECONDS,
        f"{log_path} has not all logtypes {sorted(OPENCANARY_LOGTYPES)} from {workstation_ip}",
    )


def test_sensor_ports_are_closed_to_internet(honeypot_address, ansible_vars):
    ports = {
        ansible_vars["proxy_port"],
        ansible_vars["collector_port"],
        ansible_vars["evebox_port"],
        *(
            redirect["sinkhole_port"]
            for redirect in ansible_vars["sinkhole_redirects"]
            if redirect["protocol"] == "tcp"
        ),
    }
    answering = [port for port in sorted(ports) if not is_closed(honeypot_address, port)]
    assert answering == [], f"Sensor ports that answer on {honeypot_address}: {answering}"


def test_honeypot_cannot_connect_to_other_honeypots(
    connect_from_honeypot, honeypot_vars, peer_private_ips
):
    ports = {
        22,
        *honeypot_vars["honeypot_port_redirects"].values(),
        honeypot_vars["opencanary_mssql_port"],
        honeypot_vars["opencanary_mysql_port"],
        honeypot_vars["opencanary_smb_public_port"],
    }
    connections = {
        (name, port): connect_from_honeypot(address, port, PEER_TIMEOUT_SECONDS).rc
        for name, address in peer_private_ips.items()
        for port in sorted(ports)
    }
    not_dropped = {target: rc for target, rc in connections.items() if rc != TIMED_OUT}
    assert not_dropped == {}, f"connections to other Honeypots that did not time out: {not_dropped}"


def test_honeypot_cannot_ping_other_honeypots(honeypot, peer_private_ips):
    pings = {
        name: honeypot.run("ping -c 1 -W %s %s", str(PEER_TIMEOUT_SECONDS), address).rc
        for name, address in peer_private_ips.items()
    }
    answered = {name: rc for name, rc in pings.items() if rc != PING_NO_REPLY}
    assert answered == {}, f"pings to other Honeypots that did not time out: {answered}"


def test_containment_drops_new_connection(containment_drops, connect_to_internet):
    before = containment_drops()
    connection = connect_to_internet()
    after = containment_drops()
    assert connection.rc == TIMED_OUT, f"direct outbound connection: {connection}"
    assert after > before, f"Containment drops before={before} after={after}"


def test_suricata_alerts_on_canary(
    run_in_cowrie, read_canary_event, eve_offset, canary, canary_nonce
):
    run_in_cowrie(f"echo {canary['content']} {canary_nonce}")
    poll(
        lambda: read_canary_event(eve_offset, canary["sid"], "allowed"),
        LOG_TIMEOUT_SECONDS,
        POLL_SECONDS,
        f"no alert with SID {canary['sid']} for this Honeypot in {EVE_LOG}",
    )


def test_suricata_drops_canary_in_ips_mode(
    run_in_cowrie, read_canary_event, eve_offset, ansible_vars, canary_nonce
):
    if ansible_vars["suricata_mode"] != "ips":
        pytest.skip("Suricata runs in IDS mode")
    drop = ansible_vars["suricata_canary_rules"]["drop"]
    session = run_in_cowrie(f"echo {drop['content']} {canary_nonce}", timeout=20)
    assert not json.loads(session.stdout or "{}").get("command_completed"), session.stdout
    poll(
        lambda: read_canary_event(eve_offset, drop["sid"], "blocked"),
        LOG_TIMEOUT_SECONDS,
        POLL_SECONDS,
        f"no blocked alert with SID {drop['sid']} for this Honeypot in {EVE_LOG}",
    )


@pytest.mark.timeout(240)
def test_suricata_detects_smb(host, honeypot_address, honeypot_vars, workstation_ip, eve_offset):
    run_probe("opencanary_smb_probe.py", honeypot_address)
    script = (REMOTE_SCRIPTS / "eve_app_protos.py").read_text()

    def is_detected():
        result = host.run(
            "python3 -c %s %s %s %s %s 445",
            script,
            EVE_LOG,
            str(eve_offset),
            workstation_ip,
            honeypot_vars["ansible_host"],
        )
        return result.rc == 0 and "smb" in json.loads(result.stdout)

    poll(
        is_detected,
        EVE_FLOW_TIMEOUT_SECONDS,
        POLL_SECONDS,
        f"no EVE event with app_proto smb on port 445 of this Honeypot in {EVE_LOG}",
    )


def test_suricata_captures_canary_flow(host, run_in_cowrie, canary, canary_nonce):
    sent_at = host.check_output("date +%s")
    text = f"{canary['content']} {canary_nonce}"
    run_in_cowrie(f"echo {text}")
    poll(
        lambda: host.run(
            "find /var/log/suricata -maxdepth 1 -name 'log.pcap*' -newermt %s "
            "-exec grep --files-with-matches --text --fixed-strings --regexp %s {} +",
            f"@{sent_at}",
            text,
        ).stdout.strip(),
        LOG_TIMEOUT_SECONDS,
        POLL_SECONDS,
        "no PCAP file holds the canary flow",
    )


def test_evebox_shows_canary(
    host, run_in_cowrie, honeypot_vars, workstation_ip, ansible_vars, canary, canary_nonce
):
    sent_at = datetime.fromtimestamp(int(host.check_output("date +%s")), UTC)
    run_in_cowrie(f"echo {canary['content']} {canary_nonce}")
    query = (
        f"alert.signature_id:{canary['sid']} src_ip:{workstation_ip} "
        f"dest_ip:{honeypot_vars['ansible_host']} @after:{sent_at:%Y-%m-%dT%H:%M:%SZ}"
    )

    def is_shown():
        result = host.run(
            "curl --silent --fail --max-time 20 --get --data-urlencode event_type=alert "
            "--data-urlencode %s %s",
            f"query_string={query}",
            f"http://127.0.0.1:{ansible_vars['evebox_port']}/api/events",
        )
        return result.rc == 0 and json.loads(result.stdout).get("events")

    poll(is_shown, LOG_TIMEOUT_SECONDS, POLL_SECONDS, f"EveBox has no event for {query}")
