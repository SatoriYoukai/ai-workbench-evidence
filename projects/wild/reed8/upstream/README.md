# DS1307 date/time summaries and rate labels

**Local patch proposal.** Neither project has been contacted. These changes have not been submitted or accepted.

The [500 kHz recording](../examples/rtc.sr) in sigrok-dumps exposes two independent annotation errors in [libsigrokdecode at `71f45144`](https://github.com/sigrokproject/libsigrokdecode/blob/71f451443029322d57376214c330b518efd84f88/decoders/ds1307/pd.py#L125-L141). The decoded register values are already available. Each patch changes only how one value is presented.

| Samples | Evidence from the capture | Original output | Proposed output |
|---|---|---|---|
| 10–552 | Register 02h is `0x68`. Samples 273–278 say `PM` and 278–303 say `Hour: 8`. | `08:39:41` with no suffix | `20:39:41` |
| 531–541 | Register 07h is `0x03`. RS is 3 and SQWE is 0. The long annotation already says `32768Hz`. | `RS: 0` | `RS: 32768Hz` |

[Stock CLI output](evidence/stock.txt) · [Hours patch only](evidence/hours.txt) · [Rate patch only](evidence/rate.txt) · [Both patches](evidence/both.txt) · [Regression results](evidence/summary.txt)

## Changes for review

1. [Keep the 12-hour field and normalize the summary](0001-ds1307-summary-hours.patch). Register 02h uses bit 6 for mode and bit 5 for PM in 12-hour mode. The existing bit annotations correctly distinguish AM and PM, but the stored hour drops that distinction. Preserve the raw BCD hour for the bit annotation. Store its 24-hour equivalent for the existing unsuffixed read and write summaries. This gives midnight as 00, noon as 12, 8 AM as 08 and 8 PM as 20. The 24-hour branch is untouched.
2. [Use the selected rate in the short RS label](0002-ds1307-rate-label.patch). The [control handler](https://github.com/sigrokproject/libsigrokdecode/blob/71f451443029322d57376214c330b518efd84f88/decoders/ds1307/pd.py#L168-L182) uses SQWE for one abbreviated string. Use the same rate as the four longer strings, consistent with the [annotation API](https://sigrok.org/wiki/Protocol_decoder_API#Backend_library). With SQWE clear, this is the configured rate only. The pin level then follows OUT.
3. [Update two expected lines](sigrok-test/0001-ds1307-annotations.patch) in the **separate** [sigrok-test repository](https://github.com/sigrokproject/sigrok-test/blob/fc52cda196a4ee9fa536393dacd58eacde1f0754/decoder/test/ds1307/rtc_ds1307_500khz_sqw32khz_mode12h_pm.output#L37-L38). The companion patch expects both decoder patches. The other 36 lines and the entire 200 kHz fixture stay unchanged.

The [DS1307 data sheet, pp. 8–9](https://www.analog.com/media/en/technical-documentation/data-sheets/DS1307.pdf#page=8) defines both register layouts. Weekday numbering is user-defined and sequential. The decoder's existing weekday convention stays in place. [Earlier work on this capture](https://github.com/sigrokproject/libsigrokdecode/commit/b3f6033022006c8f4ee88a70155f3571bee1a2ca) addressed the PM bit and frequency units. The two display paths here are separate from those fixes.

## Reproduce

From this directory, a matching native CLI shows all annotation variants at log level 4. The default verbosity hides the short RS text. The first command reproduces the original issue with an unpatched installation.

```sh
sigrok-cli -l 4 -i ../examples/rtc.sr -P i2c:scl=CLK:sda=DATA,ds1307 -A ds1307
python3 verify.py --decoders /path/to/libsigrokdecode/decoders
```

For the extracted [official x86-64 Linux nightly AppImage](https://sigrok.org/wiki/Downloads#Linux_AppImage_binaries), only Python 3, Git and the extracted files are needed.

```sh
python3 verify.py --appdir /path/to/squashfs-root --logs /tmp/ds1307-logs
```

The verifier works in temporary copies, checks the input hashes, runs `git apply --check` before each patch and verifies the decoder search order reported by the CLI. It invokes the extracted CLI binary directly because the AppRun wrapper appends its bundled decoders to the search path. Supply `--capture /path/to/rtc_ds1307_500khz_sqw32khz_mode12h_pm.sr` if the main example is elsewhere.

To apply the proposals to local checkouts after inspection, set the two paths below to the respective repository roots.

```sh
DECODE=/path/to/libsigrokdecode
TEST=/path/to/sigrok-test
git -C "$DECODE" apply --check "$PWD"/000[12]-*.patch
git -C "$DECODE" apply "$PWD"/000[12]-*.patch
git -C "$TEST" apply --check "$PWD"/sigrok-test/0001-ds1307-annotations.patch
git -C "$TEST" apply "$PWD"/sigrok-test/0001-ds1307-annotations.patch
```

## What the checks establish

[verify.py](verify.py) sends sampled SCL and SDA waveforms through the real I²C and DS1307 decoders. Each variant receives the same 1,536 generated transactions, covering both clock modes, all 24 hours, reads and writes, both OUT values, both SQWE values and all four RS codes. The expected hour comes from the input time before BCD encoding.

| Decoder | Wrong time summaries | RS label missing the selected frequency | Bare RS numbers contradicting the register |
|---|---:|---:|---:|
| Stock | 384 | 1,536 | 1,152 |
| Hours only | 0 | 1,536 | 1,152 |
| Rate only | 384 | 0 | 0 |
| Both | 0 | 0 | 0 |

Of the 1,536 stock labels, 384 show an enable bit that coincidentally equals the numeric RS code. The remaining 1,152 are wrong even if interpreted as raw codes. The rate patch prints a frequency in every case. The verifier also checks all unaffected annotation texts and sample intervals against the stock run.

Both recordings listed in the [upstream DS1307 test configuration](https://github.com/sigrokproject/sigrok-test/blob/fc52cda196a4ee9fa536393dacd58eacde1f0754/decoder/test/ds1307/test.conf) are covered. The CLI calls the instance `ds1307-1`, so the comparison uses the test suite's `ds1307` name.

- **500 kHz.** The unmodified 38-line output matches the upstream file by SHA-256. The verifier applies the companion patch to those bytes and checks the combined decoder output against the result.
- **200 kHz.** The [second capture](fixtures/rtc_ds1307_200khz.sr) starts at a START edge. To reproduce the explicit high initial pin levels in `test.conf`, the verifier prepends one idle sample in memory, runs the original logic bytes at 200 kHz and subtracts one from each reported interval endpoint. All 232 lines, including the initial write and seven reads, match the untouched upstream file in all four runs.

The [separate native pdtest run](native/README.md) also passed both DS1307 cases with the updated fixture and both decoder fixes. The rest of the sigrok test suite, partial register reads, invalid BCD values and physical outputs are outside this check.

## Pinned inputs

- [libsigrokdecode](https://github.com/sigrokproject/libsigrokdecode/tree/71f451443029322d57376214c330b518efd84f88) at `71f451443029322d57376214c330b518efd84f88`. The decoder file has Git blob ID `f93ae63edf1fcb3bf7da6f1e9022ac74f1e30cc2`, identical to the AppImage copy.
- [sigrok-test](https://github.com/sigrokproject/sigrok-test/tree/fc52cda196a4ee9fa536393dacd58eacde1f0754/decoder/test/ds1307) at `fc52cda196a4ee9fa536393dacd58eacde1f0754`. Original 500 kHz fixture blob `9f6f73a10e814327fbf88d751e00bce695daf23c`.
- [sigrok-dumps](https://github.com/sigrokproject/sigrok-dumps/tree/0ad13477abc959d37fc9a5acbd23901c371c9c76/i2c/rtc_dallas_ds1307) at `0ad13477abc959d37fc9a5acbd23901c371c9c76`. The two recordings are byte-for-byte copies of [the 500 kHz file](https://raw.githubusercontent.com/sigrokproject/sigrok-dumps/0ad13477abc959d37fc9a5acbd23901c371c9c76/i2c/rtc_dallas_ds1307/rtc_ds1307_500khz_sqw32khz_mode12h_pm.sr) and [the 200 kHz file](https://raw.githubusercontent.com/sigrokproject/sigrok-dumps/0ad13477abc959d37fc9a5acbd23901c371c9c76/i2c/rtc_dallas_ds1307/rtc_ds1307_200khz.sr). The [repository notice](https://github.com/sigrokproject/sigrok-dumps/blob/0ad13477abc959d37fc9a5acbd23901c371c9c76/README) releases dumps into the public domain unless specified otherwise.
- [sigrok-cli](https://github.com/sigrokproject/sigrok-cli/blob/f44dd91347e7ac797cefc23162b9fcf0b7329f1f/decode.c#L780-L817) `0.8.0-git-f44dd91`, libsigrok `0.6.0-git-883c2ac`, libsigrokdecode `0.6.0-git-71f4514`. The nightly download can change. The tested AppImage has SHA-256 `b551cb26e8bd3261bb650fac98e62b70a6786f7f5521d62e86bc7e30cebf4475`.
