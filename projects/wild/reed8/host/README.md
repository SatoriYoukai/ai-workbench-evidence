# Reed 8 host

Run these commands from the project root with Python 3.10 or later. The [CLI](reed8.py) opens a device only for a serial command with an explicit `--port`. It never scans ports. The [protocol client](reed8_protocol.py), [file exporters](reed8_formats.py), and offline tests use only the standard library.

## Try the real recording offline

```sh
python host/reed8.py convert examples/rtc.bin --div 24 -o rtc.sr -o rtc.vcd
```

Open `rtc.sr` in PulseView or `rtc.vcd` in a waveform viewer. The trace has 1,000 samples at 500 kHz. D0 is SCL and D1 is SDA. The 2 ms record includes a DS1307 read. The [source notes](../docs/inputs.md) describe the original recording.

The command also writes `rtc.sr.json`. The sidecar includes the raw data hash, sample count and exact timing. Use `--metadata mytrace.json` to name it. Every output must be new, including the sidecar. A name collision stops the command before it opens a port. Repeat `-o` to write several formats from one capture.

## Use a serial port

Serial commands require [pySerial](https://pyserial.readthedocs.io/en/latest/pyserial_api.html), tested with version 3.5. Install it in your chosen Python environment with `python -m pip install pyserial==3.5`. Substitute the local instrument port for `COM4`. The link uses 115200 baud, 8N1 and no flow control.

```sh
python host/reed8.py info --port COM4
python host/reed8.py status --port COM4
python host/reed8.py capture --port COM4 --count 4096 --div 24 --pre 256 --edge --mask 0x01 --value 1 -o edge.bin -o edge.sr
python host/reed8.py read --port COM4 --count 4096 --div 24 --trigger-index 256 -o reread.vcd
```

This capture waits for D0 to rise. At least 256 real samples precede the trigger. Sample 256 is the matching sample, and 3,839 more follow. A separate `read` can retrieve the same data again. **A new arm replaces any completed record.** To stop an acquisition or discard a stored record explicitly, use `python host/reed8.py abort --port COM4`.

| Option | Meaning |
|---|---|
| `--count N` | 1–65,536 total samples. Required for capture, optional length check for read. |
| `--pre P` | 0 through N−1. The trigger index is P. Default 0. |
| `--mode level` | Trigger on `((sample ^ value) & mask) == 0` after prefill. The default mask 0 is unconditional. |
| `--mode edge` or `--edge` | Trigger on a transition from unmatched to matched. Requires a nonzero mask and a previous real sample, even at P=0. |
| `--mask`, `--value` | 8-bit integers in decimal, hex or binary. For D1 falling, use `--edge --mask 0x02 --value 0`. |
| `--div D` | 1–65,536 device clock cycles per sample. Capture defaults to D=1. |
| `--period 2us` or `--rate 500000` | Alternatives to DIV. Rates are in Hz. Periods accept s, ms, us, ns or ps. |
| `--timeout SEC` | Wait for capture completion. Default 30 seconds plus one full record duration. The timer starts after arm succeeds. |
| `--poll SEC` | Interval between status checks, default 0.05 seconds. |
| `--io-timeout SEC` | Per-exchange deadline, default 12 seconds. A full 65,536-byte response needs at least 5.69 seconds at nominal line rate. |

The capture deadline is checked between complete status exchanges. A timeout or keyboard interrupt leaves acquisition state on the device. Check status before deciding whether to read or abort. An exchange timeout or corrupt frame invalidates that client connection. The client never retries an arm or silently discards a capture.

Success prints JSON to stdout. Operational errors return exit code 1 and a JSON diagnostic on stderr. Argument syntax errors return 2. Use `python host/reed8.py capture --help` for the full syntax.

## Keep the timebase

The [wire protocol](../docs/interfaces.md#wire-protocol) returns chronological bytes on read. It carries no timing or trigger configuration in that response. A standalone `read` or `convert` may write raw bytes without specifying timing. To export a timed file, supply the actual divider or its equivalent period or rate. Use `--trigger-index` only if the trigger position is known. Unknown fields are null.

- **Raw .bin** has one byte per sample, with D0 at bit 0 and D7 at bit 7. Accepted records contain 1–65,536 samples.
- **VCD** uses a 1 ps timescale. Each timestamp is rounded independently from `index × D / 12000000` seconds, with at most 1/3 ps error. A final marker closes the last sample interval. For sample-based importers, use an appropriate downsampling factor. The 500 kHz example has 2,000,000 ticks per sample.
- **[Sigrok session v2](https://sigrok.org/wiki/File_format:Sigrok/v2)** uses the nearest whole Hz for its samplerate field. The ZIP comment also stores the exact JSON metadata. The sample bytes are unchanged.
- **JSON** stores exact quantities as `numerator`, `denominator` and an `approx` number. Hardware period selection rounds to the closest integer number of clocks, with ties going to the larger divider. `period_error_ps` is selected minus requested period. The file-specific errors are represented minus hardware timing. `duration_ps` covers N sample intervals. The last sample begins at `last_sample_ps`, one interval earlier.

For example, DIV=7 gives exactly 12,000,000/7 samples per second. The session header reads 1,714,286 Hz. The sidecar records the +2/7 Hz difference and its effect on record duration.

## Embed the client

```python
from host.reed8_protocol import Reed8, Status

def fetch_if_ready(stream):
    device = Reed8(stream, timeout=12)
    if device.status() & Status.DONE:
        return device.read()
    return None
```

Supply an open stream with `write(bytes) -> int` and `read(size) -> bytes`. The caller owns its lifetime and must give blocking I/O calls finite timeouts. The client handles fragmented I/O and serializes commands. It checks operation echo, body lengths, status values and both checksum bytes. A valid device error raises `DeviceError` with `.op` and `.status`. Transport failures and protocol errors stop further use of the same client. A capture wait timeout leaves the connection usable after a complete exchange.

Use `device.arm(count, div=1, pre=0, mask=0, value=0, edge=False)` for asynchronous acquisition, then poll `device.status()` and call `device.read(count=None)`. The convenience method `device.capture(..., timeout=30.0, poll_interval=0.05)` returns bytes. `device.info()` returns the identification string and `device.abort()` clears the device. Counts and dividers here are actual values. The client encodes the minus-one fields.

## Reproduce the checks

```sh
python -B -m unittest discover -s host -v
python host/check_sigrok.py
```

The first command uses a scripted serial stream, independent weighted checksums, malformed frames, full-length records and 256 deterministic randomized exchanges. It also checks CLI validation, file protection, timing and both exporters. No hardware is opened.

The [optional interoperability check](check_sigrok.py) uses a real `sigrok-cli` from PATH. Supply `--cli /path/to/sigrok-cli` or `--appdir /path/to/squashfs-root` for the extracted Linux AppImage. It compares both exports against the original 1,000 bytes and checks the session's 115 I²C annotations and sample positions. See the [recorded result](sigrok-check.txt). These checks cover the software path. They do not establish physical UART or probe performance.
