# Updating TouchRack

This procedure applies to the systemd installation under `/opt/touchrack` on a Linux host with a physical virtual console. It does not apply to editable development installs.

## Release and deployment are separate gates

Use a published, immutable release tag, not a moving branch. Record the expected commit, the currently installed package version, and the target version. A release is not operationally consolidated on the reference host until deployment and physical smoke tests pass. Do not silently deploy an unreleased development tree; see the explicit candidate exception below.

## 1. Prepare the update

From a trusted checkout:

```sh
git fetch --tags
git rev-parse 'vX.Y.Z^{commit}'
```

Compare the resolved commit against the published release. Create a clean source tree for that exact commit with `git archive` or a detached worktree. Transfer it to the target if working remotely. Do not copy local configuration, SSH identities, or development environments into the release tree.

On the target, inspect the installed version and service:

```sh
sudo /opt/touchrack/venv/bin/python -c 'from importlib.metadata import version; print(version("touchrack"))'
systemctl show homelab-touch-console.service -p ActiveState -p MainPID -p NRestarts
```

Allow a maintenance window: the installer builds and installs a wheel and may need network access to package indexes. Ensure sufficient disk space for the current runtime, a backup and the new runtime. Do not run concurrent installers.

## 2. Preserve the current installation

Before stopping the service, create a root-only backup of `/opt/touchrack`, `/etc/systemd/system/homelab-touch-console.service` and `/etc/touchrack`. Preserve permissions and symlinks. The configuration backup may contain credentials and SSH keys; never attach it to public issues. Record a manifest of configuration file hashes, without publishing file contents. Keep the backup until the new release passes its soak test.

## 3. Install and start

From the verified clean release source tree on the target:

```sh
sudo systemctl stop homelab-touch-console.service
sudo ./scripts/install-systemd.sh
sudo systemctl start homelab-touch-console.service
```

The v5.0.1 installer preserves existing configuration, uses a root-owned non-editable runtime and rolls back runtime/unit replacement if its installation transaction fails. It does not provide post-install health rollback: retain the separate backup from step 2. If the installer fails, do not blindly continue to start a new runtime; inspect the failure and verify the restored version first.

## 4. Validate

```sh
sudo /opt/touchrack/venv/bin/python -c 'from importlib.metadata import version; print(version("touchrack"))'
systemctl show homelab-touch-console.service -p ActiveState -p SubState -p MainPID -p NRestarts
sudo journalctl -u homelab-touch-console.service --since '10 minutes ago' --no-pager
```

Verify the target version, stable process identity, a live application on the intended VT, and unchanged configuration hashes. Check the physical UI, touch, sleep, first-touch wake protection, local and remote nodes, and recovery after a controlled external wake (where supported). An active systemd unit alone does not establish a healthy UI. Record the release commit, timestamps and results; retain logs privately until reviewed.

## 5. Rollback

If installation or runtime validation fails, stop the service and inspect the installer transaction state. Restore the backed-up runtime to its original absolute path and the previous service unit, preserving ownership and permissions. Retain the failed runtime separately for diagnostics. Do not overwrite configuration automatically: compare the manifest and restore only if needed and explicitly reviewed. Run `sudo systemctl daemon-reload`, start the previous service, and verify its version and physical operation. If rollback cannot be validated, leave the incident open and investigate the retained backup and installer artifacts.

## 6. Close the deployment

Record the deployed version in the reference-host inventory and complete the physical smoke and soak tests. Keep release publication, deployment verification and regression evidence linked to the tracking issue. Remove sensitive backup artifacts only under the operator's retention policy after the rollback window has closed.

## Automated update (5.0.2 and later)

From the trusted target source tree on the target host, run:

```sh
sudo bash scripts/update-systemd.sh 5.0.1 5.0.2
```

Substitute the actual installed and target versions. The updater refuses a
version mismatch and requires an active existing installation. It preserves a
private backup and dependency inventories, invokes the existing installer,
and verifies the service and its tty1 application child for 30 seconds. It
attempts rollback on failure; configuration changes require manual review.
Do not run the standalone installer concurrently. The update lock serializes
updater instances only. Keep the backup path printed by the updater.

The updater does not authenticate the source tree: verify the source commit
or archive through a trusted channel before running any code as root. The
service checks do not replace physical smoke tests. For a pre-release test,
use an explicitly approved immutable candidate commit and record its hash;
never use a moving branch. Treat a successful candidate deployment as a
separate gate from publication, and retain the prior release backup until
physical validation and the soak test pass. If validation fails, restore the
previous runtime and unit following the rollback procedure above.

## Console integrity

TouchRack reconciles the Linux VT blanking state and requests a complete
screen repaint after a successful touch wake. External kernel or system
messages may still overwrite portions of the active console. Allow the
screen to sleep and wake it again to recover the display. This is a
mitigation, not exclusive ownership of kernel console output. TouchRack
does not change global kernel printk or systemd logging policy. If the
problem persists, inspect `journalctl -k -b` and `journalctl -t touchrack -b`
locally and redact sensitive information before sharing diagnostics.

## DRM scanout recovery

On supported single-card DRM/fbcon systems, TouchRack 5.0.3 optionally reads
DRM atomic state from debugfs while the virtual console is blanked and idle.
If scanout is unexpectedly active, the display worker attempts a wake followed
by immediate blanking and verifies the result. Attempts are rate-limited.
If debugfs is unavailable, the card or framebuffer ownership is ambiguous,
or the state cannot be parsed, the existing VT-only policy remains in effect.
No DRM character device is opened by this detector. Do not mount debugfs or
relax service security solely to enable this optional mitigation.
