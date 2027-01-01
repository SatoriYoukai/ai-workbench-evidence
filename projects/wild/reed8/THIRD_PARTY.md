# Third-party material in Reed 8

The standalone [browser notices](browser/THIRD_PARTY.txt) are also embedded in [Reed8.html](../Reed8.html). They identify the CXXRTL runtime headers and linked WASI / LLVM components. The bundled WebAssembly module includes compiled portions of those runtimes. The Yosys and compiler distributions themselves are installation prerequisites for a rebuild and are not bundled.

## Logic recordings

The [sigrok-dumps notice](https://github.com/sigrokproject/sigrok-dumps/blob/0ad13477abc959d37fc9a5acbd23901c371c9c76/README#L40-L44) places dump files in the public domain unless the corresponding recording says otherwise. The packed RTC captures, LCD recording and accelerometer recording, excerpts and transformed signal bytes use that revision. Acquisition details and source links appear in [input provenance](docs/inputs.md), [blind-test sources](verification/blind/PLAN.md) and the [decoder regression](upstream/README.md). These recordings were supplied by the sigrok community. They were made on other instruments.

## Processor tests and board

The project includes a source subset of riscv-tests at [7cd98fb4](https://github.com/riscv-software-src/riscv-tests/tree/7cd98fb4c6c96ef2b9c98f232a3538d444eb089e). See [its license](vendor/riscv-tests/LICENSE) and retained headers. The test harness and bare-metal environment are project-specific. The project targets an iCEBreaker v1.0e. The [board and pad assignments](docs/inputs.md) were checked against the public design. No board artwork or third-party PCB design files are distributed here.

## Local patches and test output

The two patches in [upstream](upstream/README.md) are proposed changes to [the DS1307 decoder source](https://github.com/sigrokproject/libsigrokdecode/blob/71f451443029322d57376214c330b518efd84f88/decoders/ds1307/pd.py). The patch context comes from libsigrokdecode. The decoder header credits Uwe Hermann (2012–2020) and Matt Ranostay (2013). The source is distributed under GNU GPL version 2 or later. The repository's original [GPL text](upstream/COPYING) is included. The paired expected-output patch targets the [separate sigrok-test fixture](https://github.com/sigrokproject/sigrok-test/blob/fc52cda196a4ee9fa536393dacd58eacde1f0754/decoder/test/ds1307/rtc_ds1307_500khz_sqw32khz_mode12h_pm.output). The tests retain original and changed tool outputs so their differences can be audited. No sigrok binaries, system libraries, decoder modules or modified executables are shipped here. No upstream acceptance or endorsement is implied.

## Distribution scope

Included materials remain subject to their respective notices. No blanket project license is granted by this notice. The verifier checks file consistency against the supplied manifest. It provides no digital signature or independent timestamp.
