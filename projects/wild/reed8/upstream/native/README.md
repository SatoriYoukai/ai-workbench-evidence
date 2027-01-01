# DS1307 tests with the upstream runner

**Both DS1307 tests pass with the two decoder fixes and the updated fixture.** The 200 kHz capture passes in every pairing. Using the corrected 500 kHz fixture with the stock decoder exposes precisely the two reported defects. No other protocol tests were run.

[Full pdtest output and diffs](pdtest.txt) · [Test driver](verify_pdtest.py) · [Patches and CLI checks](../README.md)

The table reports the 500 kHz result. Each cell corresponds to one run of the upstream runner against both DS1307 captures. A mismatch names the only rows that differ.

| Decoder | Original 500 kHz fixture | Updated 500 kHz fixture |
|---|---|---|
| Stock | Pass | RS and time |
| Hours fix | Time | RS |
| Rate fix | RS | Time |
| Both fixes | RS and time | Pass |

The runner returned 0 for each passing pair and 2 for each of the six deliberate mismatches. The driver checks both per-test statuses, the return code and every line of the reported diff. A missing test, an extra change, an execution error or a mismatched sample span fails the check. The two relevant rows cover samples 531–541 and 10–552.

## Run with an existing sigrok build

Use an original [sigrok-test checkout at `fc52cda1`](https://github.com/sigrokproject/sigrok-test/tree/fc52cda196a4ee9fa536393dacd58eacde1f0754) with a built `decoder/runtc` and the [original decoders at `71f45144`](https://github.com/sigrokproject/libsigrokdecode/tree/71f451443029322d57376214c330b518efd84f88/decoders). From this directory, run the following command with Python 3 and Git.

```sh
python3 verify_pdtest.py --sigrok-test /path/to/sigrok-test \
    --decoders /path/to/libsigrokdecode/decoders
```

The driver checks the original files against pinned SHA-256 values. It then creates temporary decoder and fixture copies and runs the original [pdtest](https://github.com/sigrokproject/sigrok-test/blob/fc52cda196a4ee9fa536393dacd58eacde1f0754/decoder/pdtest) with `-r -v -S <dumps> ds1307`. The original [test.conf](https://github.com/sigrokproject/sigrok-test/blob/fc52cda196a4ee9fa536393dacd58eacde1f0754/decoder/test/ds1307/test.conf) sets the two initial pin levels. Both original session files are read unchanged. No CLI text conversion, extra samples or adjustments to sample numbers are involved in this native check.

## Reproduce the local build

The local run used Ubuntu 22.04 x86-64 under WSL and the [extracted AppImage described here](../README.md#pinned-inputs). [rebuild.py](rebuild.py) uses Python 3.10+, Git, `dpkg-deb` and GNU `ld`. The optional download step uses `curl`. The 16 build inputs are listed with URLs and SHA-256 values in [sources.txt](sources.txt). The Ubuntu packages total about 9.5 MB. No package installation or root access is needed.

```sh
python3 rebuild.py --cache ./build-inputs --fetch
python3 rebuild.py --cache ./build-inputs --appdir /path/to/squashfs-root
```

The first command fetches missing inputs and verifies all 16. The second command works offline with that cache. It extracts headers, startup objects and TinyCC in a temporary directory and compiles the unmodified upstream [runtc.c](https://github.com/sigrokproject/sigrok-test/blob/fc52cda196a4ee9fa536393dacd58eacde1f0754/decoder/runtc.c). The local build uses a minimal configuration header with `DECODERS_DIR` set to `NULL` and `HAVE_SRD_SESSION_SEND_EOF` set to 1. It uses the upstream version header templates directly because this source uses no version macros. The driver points `SIGROKDECODE_PATH` at each decoder copy.

The test binary linked against the AppImage's libsigrok, libsigrokdecode, GLib and Python 3.8 libraries plus the host C library. The local compiler was TinyCC 0.9.27 and the linker was GNU ld 2.38. The original test programs, decoder sources, captures and expected output files remain untouched. Only the temporary copies receive the proposed patches.
