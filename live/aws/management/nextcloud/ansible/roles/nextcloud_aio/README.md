# `nextcloud_aio` role

The role starts the Nextcloud AIO Mastercontainer in its default built-in Apache mode. The role selects no optional containers. The operator selects them in the AIO admin interface, and the Mastercontainer keeps that selection in its volume. For the terms, see [CONTEXT.md](../../../../CONTEXT.md). For the SSM transport, see [ADR-0001](../../../../../../../docs/adr/0001-ansible-over-ssm.md).

## What it does

1. Makes sure that Docker Engine is installed and reachable. If not, the role fails. `user_data` installs Docker at first boot, in `live/aws/management/nextcloud/user_data_next_cloud.sh`. This role does not install it.
2. Installs the Python Docker SDK that the `community.docker` modules need on the host.
3. Creates or updates the Mastercontainer with `community.docker.docker_container`. A second run changes nothing.

The AIO admin interface binds to `nextcloud_aio_admin_bind`, which is `127.0.0.1` by default. The interface is not open to the internet.

## Requires

- `become: true`, for the apt install and the Docker socket.
- The `community.docker` collection, pinned in `../../requirements.yml`.

## Variables

See [`defaults/main.yml`](defaults/main.yml). AIO requires the volume name in `nextcloud_aio_config_volume`. Do not change it.

## Verify

After `playbooks/nextcloud-aio.yml`, forward port 8080 over SSM and open the AIO setup page. See [Verify the AIO mastercontainer](../../README.md#verify-the-aio-mastercontainer).
