# `system_swap` role

The role makes a persistent swap file on the Nextcloud instance. The instance has no swap by default. Without swap, the AIO stack can use all memory, and the kernel OOM killer then stops processes in the stack.

The playbook runs this role before `nextcloud_aio`, so swap exists before the stack starts.

## What it does

1. Allocates the swap file `system_swap_file` of `system_swap_size_mb`, with mode `0600`, if the file does not exist.
2. Formats the file with `mkswap`, if it has no swap signature.
3. Adds the file to `/etc/fstab` and enables it with `swapon`.
4. Sets `vm.swappiness` to `system_swap_swappiness` in `/etc/sysctl.d/99-swappiness.conf`. A low value makes swap an overflow, not the first resort.

A second run changes nothing.

## Requires

- `become: true`. The role writes to `/`, `/etc/fstab` and `/etc/sysctl.d`, and runs `swapon`.

## Variables

See [`defaults/main.yml`](defaults/main.yml).

## Verify

On the instance, in an SSM session, `swapon --show` lists the swap file. `free -m` shows a `Swap` total that is not zero.
