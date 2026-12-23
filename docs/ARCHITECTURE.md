# Architecture

TouchRack runs on a physical Linux virtual console through systemd and
`openvt`. Textual provides the UI; the touchscreen reader uses Linux evdev.
The screen layer consumes models and snapshots, rather than issuing
provider-specific commands.

## Runtime boundaries

- `app.py`: navigation, configuration and coordination of refresh and wake.
- `touch.py`: direct input and tap recognition on a background thread.
- `display_worker.py`: serialized display operations outside the UI and touch threads.
- `screen_blank.py`: Linux virtual-console blanking, wake and state queries.
- `nodes/`: node identity, registry, runtime and provider composition.
- `transports/`: local/SSH command execution and circuit breaking.
- `providers/`: host, storage, SMART and container collection.
- `services.py`: curated service definitions, checks and normalized state.
- `screens/`: host, services, storage and container screens.
- `runtime_diagnostics.py`: diagnostic formatting.
- `operational_log.py`: bounded operational logging.
- `single_instance.py`: single-instance lock.
- `refresh_policy.py`, `button_actions.py`: refresh and button routing policies.
- `console.tcss`: Textual stylesheet.

## Display lifecycle

Scheduled collection pauses while the display is blanked. A first touch wakes
the display without activating the underlying control; an immediate refresh
of the active node follows. The display worker reconciles logical blanking
with the actual virtual-console state and can recover from external wakes.
Wake requests a repaint; it does not prevent external kernel console writes.

## Remote collection

Node runtimes share a transport and collect snapshots using read-only providers.
Connectivity is tracked per node, stale snapshots retain their original age,
and the shared SSH circuit breaker limits retries during outages.
HTTP/TCP service checks originate on the TouchRack host.

## Diagram

[Mermaid source](architecture.mmd) describes the runtime components, including
the display worker and operational logging. It is the single diagram source.

[Back to README](../README.md)
