# Configuration reference

`config.yaml` is optional; the application has built-in defaults. Explicit
node definitions and service entries have required fields. Configuration is looked up in
this order:

1. the path in `HOMELAB_CONFIG` (the installed service uses `/etc/touchrack/config.yaml`)
2. `./config.yaml`
3. `~/.config/homelab-console/config.yaml`
4. built-in defaults if the selected file is absent.

An explicit environment path takes precedence even if the file is absent.

```yaml
display:
  tty: /dev/tty1
  sleep: 1m            # 1m, 5m, 15m or "on" (never blank)

refresh:
  seconds: 30          # UI intervals: 5, 30 or 60 (default: 5)

touch:
  enabled: true
  device: auto         # or an explicit /dev/input/eventX path

storage:               # optional; omit a list to auto-detect
  mounts: [/, /boot]   # filesystems to show, in this order
  disks: [/dev/nvme0]  # devices for SMART health

services:
  file: services.yaml  # relative paths are resolved next to config.yaml
```

Top-level storage selections apply to the local node only. Remote filesystems
are discovered remotely; remote SMART devices are declared per SSH node.
Use absolute device and mount paths.

Refresh intervals are normalized to the nearest supported value (5, 30 or
60 seconds); ties select the lower interval. For example, 20 becomes 30 and
45 becomes 30. Sleep and refresh can also be changed from the screen; those
changes last until the next restart.

`services.yaml` is located through `services.file`, otherwise through
`HOMELAB_SERVICES_CONFIG`, `./services.yaml` or
`~/.config/homelab-console/services.yaml`.

Other environment variables: `HOMELAB_TOUCH=0` disables touch input, and
`HOMELAB_LOCK_FILE` sets the single-instance lock path. The installed service
sets it to `/run/touchrack/homelab-touch-console.lock`.

## Services

SERVICES is a curated dashboard, not an inventory: list only what matters.
Save this example as `services.yaml`. The `backup-sbc` entry requires the
node of that name in the remote-node example below; omit that entry for a
local-only setup.

```yaml
services:
  - id: web
    title: Web
    provider: http
    target: http://127.0.0.1:8080/health
    expect: 200
    timeout: 2
    priority: 10

  - id: dashboard
    title: Dashboard
    provider: container
    target: dashboard          # container name
    metric: memory
    priority: 20

  - id: backup-sbc
    title: Backup SSH
    node: backup-sbc           # a remote node id; omit for the local node
    provider: systemd
    target: sshd
    priority: 30
```

| Provider | Checks | Options |
| --- | --- | --- |
| `container` | container running/stopped | `metric`: `status` (default), `cpu`, `memory` (alias `mem`), `usage` |
| `systemd` | `systemctl is-active <target>` | — |
| `crux` | `/etc/rc.d/<target> status` over the node transport | — |
| `http` | HTTP status code of `<target>` URL | `expect` (default `200`), `timeout` (seconds, default `2`) |
| `tcp` | TCP connection to `host:port` | `timeout` (seconds, default `2`) |

Common fields:

- `id` — unique service identifier (required).
- `provider` and `target` — check type and target (required in these examples).
- `title` — display label (defaults to the service ID).
- `group` — service grouping field (defaults to `core`).
- `pinned` (default `true`) — pinned services are always shown, ordered by
  `priority` (lower first, default `100`). Unpinned services only appear while they are in
  `WARN` or `ERROR`, ahead of the pinned ones (ERROR before WARN).
- `node` — which node the service belongs to. Services without `node` belong
  to the local node. `container`, `systemd` and `crux` checks run on that
  node; **`http` and `tcp` checks always run from the TouchRack host**.

Every check ends up as `OK`, `IDLE`, `WARN`, `ERROR` or `UNKNOWN`. Provider failures are represented as service states rather than intentionally terminating the dashboard.

## Remote nodes

Remote Linux machines are added as nodes with an SSH transport. TouchRack uses
the system OpenSSH client with a dedicated unprivileged account, a per-node
key, a pinned host key and fixed timeouts. Add the following `nodes` mapping
to the main `config.yaml` example, not to `services.yaml`. Adapt the paths
and provision any optional helpers before enabling them:

```yaml
nodes:
  - id: touchrack-host
    title: TouchRack Host
    transport:
      type: local

  - id: backup-sbc
    title: Backup SBC
    transport:
      type: ssh
      host: 192.168.50.20
      user: touchrack-monitor
      port: 22
      connect_timeout: 3
      command_timeout: 5
      identity_file: /etc/touchrack/ssh/backup_sbc_ed25519
      known_hosts_file: /etc/touchrack/ssh/known_hosts
    # Optional: provision the corresponding helpers first.
    disk_health:
      devices: [/dev/sda]
      helper: /usr/local/libexec/touchrack-smartctl
    containers:
      helper: /usr/local/libexec/touchrack-container-inventory
```

When more than one node is configured, a node button appears in the bottom
bar. The selector shows three nodes per page, each with its last known state.

HOST, STORAGE and CONTAINERS work on remote nodes without installing anything
on them: they read standard Linux interfaces (`/proc`, `/sys`, `df`, `ip`) and
the Podman/Docker CLI. Two optional, narrowly privileged helpers add more,
without granting general `sudo` or Docker-group access:

- SMART health → [`docs/REMOTE_SMART.md`](REMOTE_SMART.md)
- root-owned containers → [`docs/REMOTE_CONTAINERS.md`](REMOTE_CONTAINERS.md)

The full provisioning procedure (account, key, host-key pinning, capability
matrix and failure behaviour) is in [`docs/REMOTE_NODES.md`](REMOTE_NODES.md).
A complete two-node example lives in
[`config.multi-node.example.yaml`](../config.multi-node.example.yaml) and
[`services.multi-node.example.yaml`](../services.multi-node.example.yaml).

[Back to README](../README.md)
