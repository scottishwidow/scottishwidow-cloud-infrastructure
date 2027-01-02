# Nextcloud

The Nextcloud environment. Its roots are in the Management account. It holds the Nextcloud instance, the Terraform that provisions it, and the Ansible that configures it. For the roots and the procedures, see [README.md](./README.md).

## Language

**Nextcloud instance**:
The single arm64 EC2 host that runs Nextcloud. It has the tag `Name=nextcloud`. The only transport to it is the SSM connection.
_Avoid_: Server, box, VM

**Nextcloud AIO**:
The All-in-One distribution of Nextcloud. It is a stack of containers (Apache, Nextcloud with PHP-FPM, PostgreSQL, Redis) that one Mastercontainer manages.
_Avoid_: "Nextcloud" alone, for the whole AIO stack

**Mastercontainer**:
The `nextcloud/all-in-one` container that manages the rest of the AIO stack through the Docker socket. It serves the AIO admin interface on port 8080.

**Control node**:
The machine that runs Ansible: the workstation of the operator. It is not the Nextcloud instance.
_Avoid_: Controller, runner

**Scratch bucket**:
The S3 bucket that the SSM connection uses to move files to the instance through presigned URLs. Its objects expire.
_Avoid_: State bucket, which is the Terraform backend bucket

**SSM connection**:
The `amazon.aws.aws_ssm` Ansible connection plugin. It is the only transport to the instance. There is no SSH and no inbound port 22.

**Public address**:
The Elastic IP of the instance. It stays when a `user_data` change replaces the instance. The security group opens ports 80 and 443 to the internet for clients and for Let's Encrypt HTTP-01 validation. The admin interface and the control plane stay on SSM.
_Avoid_: The auto-assigned public IP, which changes with the instance

**Backup policy**:
The DLM policy that takes nightly EBS snapshots of the Nextcloud instance. All Nextcloud state is on the root volume, so one snapshot holds the database and the files at the same instant. The snapshot is the restore path.
_Avoid_: "Backup" alone, for the Escape-hatch dump

**Escape-hatch dump**:
The nightly `pg_dumpall` that the [`nextcloud_pg_dump` role](./nextcloud/ansible/roles/nextcloud_pg_dump/README.md) writes to the root volume. It is not a restore path.
_Avoid_: "The backup", or a restore path equal to the snapshot
