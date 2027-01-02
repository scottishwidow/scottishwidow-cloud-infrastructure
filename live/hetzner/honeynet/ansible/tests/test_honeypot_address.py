import ftplib
import hashlib
import http.client
import ipaddress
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
COWRIE_FETCHES = {
    "wget": ("wget http://{host}/{file}", "http://{host}/{file}"),
    "wget-https": ("wget https://{host}/{file}", "https://{host}/{file}"),
    "curl-https": ("curl -o {file} https://{host}/{file}", "https://{host}/{file}"),
    "tftp": ("tftp -g -r {file} {host}", "tftp://{host}:69/{file}"),
    "ftpget": ("ftpget {host} {file}", "ftp://{host}/{file}"),
}
TFTP_READ_REQUEST = 1
TFTP_WRITE_REQUEST = 2
TFTP_ERROR = 5
TFTP_ACCESS_VIOLATION = 2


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
def fetched_file():
    return f"verify-{uuid.uuid4().hex}.sh"


@pytest.fixture
def requested_hostname(ansible_vars):
    return f"verify-{uuid.uuid4().hex}.{ansible_vars['verify_dns_query_name']}"


@pytest.fixture
def wait_for_sinkhole_event(host, honeypot_vars, eve_offset):
    script = (REMOTE_SCRIPTS / "eve_sinkhole_requests.py").read_text()

    def wait(event_type, request_name):
        def is_recorded():
            result = host.run(
                "python3 -c %s %s %s %s %s",
                script,
                EVE_LOG,
                str(eve_offset),
                honeypot_vars["ansible_host"],
                request_name,
            )
            return result.rc == 0 and event_type in json.loads(result.stdout)

        poll(
            is_recorded,
            LOG_TIMEOUT_SECONDS,
            POLL_SECONDS,
            f"no {event_type} event for {request_name} from this Honeypot in {EVE_LOG}",
        )

    return wait


@pytest.fixture
def sinkhole_ftp_replies(honeypot, ansible_vars):
    script = (REMOTE_SCRIPTS / "ftp_replies.py").read_text()

    def send(*commands):
        result = honeypot.run(
            f"python3 -c %s %s {' '.join(['%s'] * len(commands))}",
            script,
            ansible_vars["verify_internet_host"],
            *commands,
        )
        assert result.rc == 0, result.stderr
        return json.loads(result.stdout)

    return send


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
    "host_variable",
    [
        pytest.param("verify_internet_host", id="address"),
        pytest.param("verify_dns_query_name", id="hostname"),
    ],
)
@pytest.mark.parametrize("client", COWRIE_FETCHES)
def test_cowrie_download_comes_from_sinkhole(
    honeypot,
    honeypot_vars,
    run_in_cowrie,
    workstation_ip,
    sent_after,
    fetched_file,
    client,
    host_variable,
):
    command, url = (
        template.format(host=honeypot_vars[host_variable], file=fetched_file)
        for template in COWRIE_FETCHES[client]
    )
    output = command_output(run_in_cowrie(f"{command}; cat {fetched_file}; sh {fetched_file}"))
    assert honeypot_vars["sinkhole_marker"] in output, output
    assert "honeynet" not in output, output

    log_path = f"{honeypot_vars['cowrie_dir']}/var/log/cowrie/cowrie.json"
    script = (REMOTE_SCRIPTS / "cowrie_fetch.py").read_text()
    since = f"{sent_after:%Y-%m-%dT%H:%M:%S}"
    body_sha256 = hashlib.sha256(honeypot_vars["sinkhole_response_body"].encode()).hexdigest()
    expected = {
        "command_recorded": True,
        "download_sha256": body_sha256,
        "script_input_recorded": True,
    }

    def is_recorded():
        result = honeypot.run(
            "python3 -c %s %s %s %s %s %s", script, log_path, since, workstation_ip, command, url
        )
        return result.rc == 0 and json.loads(result.stdout) == expected

    poll(
        is_recorded,
        LOG_TIMEOUT_SECONDS,
        POLL_SECONDS,
        f"{log_path} has no command, download and script input of {url} from {workstation_ip} "
        f"with the SHA-256 of the Sinkhole response body",
    )


@pytest.mark.parametrize(
    ("client", "event_type"), [("wget", "http"), ("tftp", "tftp"), ("ftpget", "ftp")]
)
def test_suricata_records_file_request_to_sinkhole(
    honeypot_vars, run_in_cowrie, wait_for_sinkhole_event, fetched_file, client, event_type
):
    command, _ = COWRIE_FETCHES[client]
    run_in_cowrie(command.format(host=honeypot_vars["verify_internet_host"], file=fetched_file))
    wait_for_sinkhole_event(event_type, fetched_file)


def test_suricata_records_tls_request_to_sinkhole(honeypot, ansible_vars, wait_for_sinkhole_event):
    result = honeypot.run(
        "curl --silent --show-error --insecure --max-time 20 --output /dev/null --write-out %s %s",
        "%{local_port}",
        f"https://{ansible_vars['verify_internet_host']}/",
    )
    assert result.rc == 0, result.stderr
    wait_for_sinkhole_event("tls", result.stdout)


@pytest.mark.parametrize(
    "transport", [pytest.param("+notcp", id="udp"), pytest.param("+tcp", id="tcp")]
)
def test_suricata_records_dns_request_to_sinkhole(
    honeypot, ansible_vars, wait_for_sinkhole_event, requested_hostname, transport
):
    result = honeypot.run(
        "dig +tries=1 +time=5 %s %s %s A",
        transport,
        f"@{ansible_vars['verify_dns_query_server']}",
        requested_hostname,
    )
    assert result.rc == 0, result.stdout
    wait_for_sinkhole_event("dns", requested_hostname)


def test_sinkhole_refuses_ftp_upload_and_active_mode(sinkhole_ftp_replies, fetched_file):
    replies = sinkhole_ftp_replies(f"STOR {fetched_file}", "PORT 192,0,2,1,4,1")
    accepted = {command: reply for command, reply in replies.items() if reply[0] != "5"}
    assert accepted == {}


def test_sinkhole_ftp_gives_public_address_and_fixed_data_port(sinkhole_ftp_replies, ansible_vars):
    reply = sinkhole_ftp_replies("PASV")["PASV"]
    address, port = ftplib.parse227(reply)
    assert ipaddress.ip_address(address).is_global, reply
    assert port == ansible_vars["sinkhole_ftp_data_port"], reply


def test_sinkhole_refuses_tftp_write(honeypot, ansible_vars, fetched_file):
    script = (REMOTE_SCRIPTS / "tftp_reply.py").read_text()
    result = honeypot.run(
        "python3 -c %s %s 69 %s %s",
        script,
        ansible_vars["verify_internet_host"],
        str(TFTP_WRITE_REQUEST),
        fetched_file,
    )
    assert result.rc == 0, result.stderr
    reply = json.loads(result.stdout)
    assert reply == {"opcode": TFTP_ERROR, "code": TFTP_ACCESS_VIOLATION, "port": 69}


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


def test_sinkhole_tftp_is_closed_to_internet(honeypot_address, ansible_vars):
    (redirect,) = (
        redirect for redirect in ansible_vars["sinkhole_redirects"] if redirect["port"] == 69
    )
    for port in (redirect["port"], redirect["sinkhole_port"]):
        completed = subprocess.run(
            [
                sys.executable,
                str(REMOTE_SCRIPTS / "tftp_reply.py"),
                honeypot_address,
                str(port),
                str(TFTP_READ_REQUEST),
                "verify.sh",
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        reply = json.loads(completed.stdout)
        assert reply is None, f"TFTP answers on {honeypot_address}:{port}: {reply}"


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
