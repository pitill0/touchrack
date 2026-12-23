# Troubleshooting

| Symptom | What to check |
| --- | --- |
| `TOUCH: touch device not found` | Your controller isn't the auto-detected one. Find it with `ls /dev/input/by-id/` or `evtest` and set `touch.device` to the compatible event device. Check event types and axis ranges. |
| Taps land in the wrong place | Your controller probably reports a range other than 0–4096 (see [Hardware](HARDWARE.md)). |
| Screen stays black or shows the login prompt | `systemctl status homelab-touch-console.service` and the journal. A config error can stop startup; repeated failures can trigger systemd start limiting. Fix the config, then `sudo systemctl reset-failed homelab-touch-console.service` and start it again. |
| Garbled characters or wrong layout | Make sure the console font exists: `/usr/share/consolefonts/Uni3-Terminus32x16.psf.gz`. |
| Kernel messages overwrite the screen | Let the screen sleep and wake it again. See *Console integrity* in [`docs/UPDATING.md`](UPDATING.md). |
| Remote node shows `DOWN` | Test the exact SSH connection by hand as described in [`docs/REMOTE_NODES.md`](REMOTE_NODES.md). |
| More detail | `≡` menu → **DIAGNOSTICS** shows touch, engine, services, config and node state. |

## Operational journal

```bash
systemctl status homelab-touch-console.service
sudo journalctl -u homelab-touch-console.service -b --no-pager
sudo journalctl -t touchrack -b --no-pager
sudo journalctl -t touchrack -f
```

Look for `app.start`, `display.sleep_configured`, `touch.listening`,
`display.state_mismatch`, `display.blanked` and `node.connectivity`.
External console writes can persist while the display is active; a sleep/wake
cycle is a mitigation, not prevention. Do not change global kernel logging
just to hide messages. Redact host details and credentials before sharing logs.

[Back to README](../README.md)
