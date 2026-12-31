# How many looks a second

[Back to the page](../README.md#9-how-many-looks-a-second)

- `noticing.swift`: a small red and green window changes its colour 25 times; how long until the screen capture has seen it?
- `load.swift`: two changes 80 ms apart: is the second one seen? Then the work of the processor at rest and with something always moving.

Both use Ariel's own `ScreenCaptureEngine`: build them as a small Swift package that depends on the product `MiniSkydiveKit` in [`app/`](../../../app/). They need the permission to record the screen and show a window on it for half a minute. The output was not kept, so the numbers on the page are from our notes.
