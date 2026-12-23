# Hardware and compatibility

The documented reference build uses a **7-inch 1024×600 panel** connected
to a Linux machine. This is a reference setup, not a required form factor.
With the Terminus 32×16 console font the
panel becomes a **64×18 character console**, and the UI switches automatically
to a dedicated `compact-touch` layout at that size.

Things to know before choosing a screen:

- **Touch auto-detection currently recognises one controller**: the
  `wch.cn USB2IIC_CTP_CONTROL` (USB ID `1a86:e5e3`) used by the reference panel. Other touchscreens may work by setting `touch.device` to
  their `/dev/input/eventX` path. The reader requires absolute X/Y events
  (`ABS_X/Y` or `ABS_MT_POSITION_X/Y`) and `BTN_TOUCH` press/release events.
- **Touch coordinates are mapped from a 0–4096 range.** Controllers that report
  a different range will register taps in the wrong place for now. Check your
  panel's event range with `evtest` (an optional diagnostic tool).
- **Mounting is independent of TouchRack.** If using a rack or enclosure,
  choose a mount that matches your screen and connector positions.
- A compatible Linux virtual-console display can run without touch input
  (`touch.enabled: false`).

[Back to README](../README.md)
