# TouchRack

[![tests](https://github.com/pitill0/touchrack/actions/workflows/tests.yml/badge.svg)](https://github.com/pitill0/touchrack/actions/workflows/tests.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**A touch-first, multi-node homelab console for physical Linux displays.**

TouchRack turns a small touchscreen attached to a Linux box into a glanceable
status panel for your homelab: host health, curated services, storage and
containers, for the local machine and for remote SBCs over SSH. It runs
with [Textual](https://textual.textualize.io/) directly on a Linux virtual console (`/dev/tty1`) — no X11, Wayland, browser
or desktop environment.

> Current release: **v5.0.3rc2**. (Unpublished hardware-validation candidate; latest published release: v5.0.2.) Monitoring only by design: no controls that
> start, stop or reconfigure monitored systems.

<p align="center">
  <img
    src="docs/images/touchrack-showcase.webp"
    alt="TouchRack running on a 7-inch touchscreen as a 64x18 Linux console"
    width="100%"
  />
</p>

## TouchRack in action

See touch-to-wake, touchscreen navigation and multi-node
Linux monitoring on real hardware.

https://github.com/user-attachments/assets/e188abe3-5338-45d9-83cc-da342f036f03

## Features

Host · Services · Storage · Containers · Diagnostics

- **Host** — CPU, load, memory, disk, temperature and uptime at a glance.
- **Services** — a curated dashboard of the checks you care about: containers,
  systemd units, CRUX rc.d scripts, HTTP endpoints and TCP ports, up to 12 services per screen on the reference layout.
- **Storage** — filesystem capacity plus optional SMART health and detail.
- **Containers** — Podman/Docker summary, resource hotspots and per-container
  detail.
- **Multiple nodes** — monitor the TouchRack host and remote Linux SBCs from
  the same screen. Remote nodes need no agent, only SSH.
- **Resilient remote state** — per-node `UP` / `DOWN` / `--` connectivity,
  last good data kept and marked `STALE` when a node drops, and a shared SSH
  circuit breaker so an offline node is not hammered with retries.
- **Display sleep with a wake guard** — the screen blanks after inactivity;
  the first touch only wakes it (it never presses the button underneath), and
  data collection pauses while the screen is off.
- **Diagnostics** — display, touch, container engine, services, config and
  node state, available from the `≡` menu.

## Hardware

The reference setup uses a 7-inch 1024×600 panel and a 64×18 Linux console.
Touch auto-detection is currently limited to the WCH `1a86:e5e3` controller.
See [Hardware and compatibility](docs/HARDWARE.md) before choosing a panel.

## Requirements

- Linux with virtual consoles (`/dev/ttyN`) and systemd
- Python **3.11+** with `venv` support
- `openvt`, `setfont` and `setterm`, and a Unicode console font
- A touchscreen exposed as `/dev/input/event*` (only if touch is enabled)

Optional, per feature:

| Feature | Needs |
| --- | --- |
| SMART health in STORAGE | `smartctl` (smartmontools) |
| CONTAINERS | Podman or Docker |
| `systemd` services | `systemctl` |
| Remote nodes | the OpenSSH client on the TouchRack host |

On Ubuntu 24.04 (the reference host):

```bash
sudo apt install python3 python3-venv kbd util-linux console-setup-linux
sudo apt install smartmontools   # optional
sudo apt install podman          # optional, or Docker
```

Python dependencies (`textual`, `psutil`, `evdev`, `PyYAML`) are installed
automatically. The full matrix is in [`docs/DEPENDENCIES.md`](docs/DEPENDENCIES.md).

## Quick start

```bash
git clone --branch v5.0.2 --depth 1 \
  https://github.com/pitill0/touchrack.git
cd touchrack

cp config.example.yaml config.yaml
cp services.example.yaml services.yaml
# edit both files for your setup

sudo ./scripts/install-systemd.sh
sudo systemctl enable --now homelab-touch-console.service
```

For a first installation only. For an existing installation, use the
[update procedure](docs/UPDATING.md). Check the tag and source before running
code as root. The installer builds a non-editable, root-owned runtime in `/opt/touchrack`,
copies your `config.yaml` and `services.yaml` to `/etc/touchrack` on the
first install (later installs never overwrite them) and installs the systemd
unit. The service takes over `tty1` from the login prompt.

The installer may need access to a package index or mirror.
For a remote-node setup, see [Remote nodes](docs/REMOTE_NODES.md).

From then on, edit the configuration in **`/etc/touchrack/`** and restart:

```bash
sudo systemctl restart homelab-touch-console.service
systemctl status homelab-touch-console.service
sudo journalctl -u homelab-touch-console.service -b
```

To try it once without installing the service, see [Development](#development).

## Configuration and remote nodes

Edit `/etc/touchrack/config.yaml` and `/etc/touchrack/services.yaml` after
installation. For a first installation, edit the copied examples before
running the installer.

- [Configuration reference](docs/CONFIGURATION.md): display, touch, storage,
  environment variables, services and node options.
- [Remote node provisioning](docs/REMOTE_NODES.md): SSH accounts, host keys
  and optional privileged helpers.
- [Two-node configuration](config.multi-node.example.yaml) and
  [services example](services.multi-node.example.yaml).

## Security model

- The service runs as root on `tty1`, because it needs the console, the
  touchscreen and SMART access, inside a restrictive systemd sandbox (no new
  privileges, read-only system filesystem where enforced by systemd, no home directories, limited capabilities).
- Monitoring is read-only by design. It runs fixed commands without a local shell and
  never offers controls that change the monitored systems.
- Remote access is SSH-only, with strict host-key checking and no password
  prompts. Remote accounts should be unprivileged; the optional helpers are
  allowlisted per command (and per disk for SMART).
- `/etc/touchrack` can contain SSH private keys: keep it root-only and never
  attach it to public issues.

## Troubleshooting

See [Troubleshooting](docs/TROUBLESHOOTING.md) for touch detection, coordinates,
console recovery, remote connectivity and operational logs. The DIAGNOSTICS
screen is available from the menu.

## Updating and uninstalling

Updates (with backup, health checks and rollback) are covered in
[`docs/UPDATING.md`](docs/UPDATING.md). For example, from a verified 5.0.2 source tree on a host running 5.0.1:

```bash
sudo bash scripts/update-systemd.sh 5.0.1 5.0.2
```

To remove the service and runtime (your configuration in `/etc/touchrack` is
kept, and restoration of the `tty1` login prompt is attempted):

```bash
sudo ./scripts/uninstall-systemd.sh
```

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
```

To run a development checkout once on the physical console, use a test host
or a maintenance window. Never run it alongside the production service.
Stop the production unit if installed, and restore the previous service or
getty when done:

```bash
sudo systemctl stop getty@tty1.service
sudo openvt -c 1 -f -s -- \
  env LANG=C.UTF-8 LC_ALL=C.UTF-8 PYTHONUTF8=1 TERM=linux \
  "$(pwd)/.venv/bin/homelab-console"
```

The UI smoke tests run at the physical target size (**64×18**), so layout
regressions are caught before deployment. `CORE-LOGIC-SHA256.txt` records the
known-good hashes of the touch, blanking, single-instance and display-worker
modules.

See [Architecture](docs/ARCHITECTURE.md) for internal structure.

> **Naming note:** the project is TouchRack, but some technical names predate
> it: the command is `homelab-console`, the Python package `homelab_console`
> and the service `homelab-touch-console.service`. The legacy user configuration
> directory is `~/.config/homelab-console/`.

## License

[MIT](LICENSE)
