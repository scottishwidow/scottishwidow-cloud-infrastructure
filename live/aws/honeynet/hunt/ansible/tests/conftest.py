import gzip
import json
import os
import subprocess
from pathlib import Path

import duckdb
import pytest
import yaml
from jinja2 import Template

ANSIBLE_DIR = Path(__file__).resolve().parent.parent
PLAYBOOK_DIR = ANSIBLE_DIR / "playbooks"
VIEWS_ROLE = ANSIBLE_DIR / "roles" / "corpus_views"
SINKHOLE_VARIABLES = ANSIBLE_DIR.parents[3] / "hetzner" / "honeynet" / "ansible" / "vars"
CORPUS_BUCKET = "made-up-corpus"
ADDRESS_REGISTRY_BUCKET = "made-up-address-registry"


@pytest.fixture(scope="session")
def views_sql(tmp_path_factory):
    destination = tmp_path_factory.mktemp("views") / "views.sql"
    completed = subprocess.run(
        [
            "ansible",
            "localhost",
            "--inventory=localhost,",
            "--connection=local",
            f"--playbook-dir={PLAYBOOK_DIR}",
            "--module-name=ansible.builtin.template",
            f"--args=src={VIEWS_ROLE / 'templates' / 'views.sql.j2'} dest={destination}",
            f"--extra-vars=@{VIEWS_ROLE / 'defaults' / 'main.yml'}",
            f"--extra-vars=@{SINKHOLE_VARIABLES / 'sinkhole.yml'}",
            f"--extra-vars=corpus_bucket_name={CORPUS_BUCKET}",
            f"--extra-vars=address_registry_bucket_name={ADDRESS_REGISTRY_BUCKET}",
        ],
        cwd=ANSIBLE_DIR,
        env=os.environ | {"ANSIBLE_INVENTORY_ENABLED": "host_list"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if completed.returncode != 0:
        pytest.fail(f"render views.sql.j2: {completed.stdout}{completed.stderr}")
    return destination.read_text()


@pytest.fixture(scope="session")
def sinkhole_body():
    variables = yaml.safe_load((SINKHOLE_VARIABLES / "sinkhole.yml").read_text())
    template = Template(variables["sinkhole_response_body"], keep_trailing_newline=True)
    return template.render(variables)


@pytest.fixture
def open_views(tmp_path, views_sql):
    connections = []

    def open_database(records):
        corpus = tmp_path / CORPUS_BUCKET
        for (source, host, dt), partition_records in records.items():
            partition = corpus / f"source={source}" / f"host={host}" / f"dt={dt}"
            partition.mkdir(parents=True)
            with gzip.open(partition / "records.log.gz", "wt") as corpus_object:
                corpus_object.writelines(f"{json.dumps(record)}\n" for record in partition_records)
        connection = duckdb.connect()
        connections.append(connection)
        connection.execute("SET TimeZone = 'UTC'")
        create_address_registry(connection, tmp_path / ADDRESS_REGISTRY_BUCKET, views_sql)
        connection.execute(views_sql.replace("s3://", f"{tmp_path}/"))
        return connection

    yield open_database
    for connection in connections:
        connection.close()


def create_address_registry(connection, bucket, views_sql):
    object_key = views_sql.split(f"s3://{ADDRESS_REGISTRY_BUCKET}/", 1)[1].split("'", 1)[0]
    path = bucket / object_key
    path.parent.mkdir(parents=True)
    connection.execute(
        f"""
        COPY (
            SELECT
                0::UINTEGER AS ip_from,
                4294967295::UINTEGER AS ip_to,
                NULL::UINTEGER AS asn,
                NULL::VARCHAR AS as_organisation,
                NULL::VARCHAR AS country_code
        ) TO '{path}' (FORMAT parquet)
        """
    )
