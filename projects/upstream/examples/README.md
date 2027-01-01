# Reproduce the checks

Run commands from the project root. Use an isolated environment per application and keep Python assertions enabled. The local [observations](results.json) report distinct executions within a release. Repetition across locales or dates does not multiply the number of independent software defects.

## Sphinx 9.2.0

These checks exercise the warnings discussed in [Sphinx #14664](https://github.com/sphinx-doc/sphinx/issues/14664) and [#14347](https://github.com/sphinx-doc/sphinx/issues/14347). The process-local wrapper only falls back to English for three matched source/translation pairs. It uses the full language preference list, checks the actual selected translation and refuses other Sphinx versions.

~~~sh
python -m pip install "sphinx==9.2.0" "babel==2.19.0"
python examples/demo/sphinx_build.py --builder html --preferences
python examples/demo/sphinx_build.py --builder html --preferences --overlay
python examples/demo/sphinx_build.py --builder html --preferences --overlay --strict
~~~

With five language settings and two warning paths, six of ten unmodified builds exited 2. All ten wrapped builds succeeded. All ten strict wrapped builds exited 1 as expected for a configuration warning treated as an error. The wrapper changes no installed catalogs.

## Nikola 8.3.3

~~~sh
python -m pip install -r examples/nikola/requirements-833.txt
python examples/nikola/build_archive.py --expect baseline
python examples/nikola/build_archive.py --expect site
~~~

On the pinned default theme, six of fourteen archive builds failed. Arabic and Slovak date tokens trigger lookup errors and the `cz` alias needs an explicit locale mapping to `cs`. The example site sets that mapping and uses a local derived theme. It retains the localized dates but drops the surrounding wording from the two affected languages. All fourteen site builds passed in strict mode. The two template entries must be merged carefully into any custom theme.

## Gramps 6.0.8

Download the [pinned source archive](https://files.pythonhosted.org/packages/7f/e0/aa7c297696db5e4f5288dead53fac051f61117294af35958573648a83043/gramps-6.0.8.tar.gz). Both scripts verify the [release digest](gramps/release.json) before loading selected original definitions. GNU gettext `msgfmt` must be on PATH. These checks used version 0.21.

~~~sh
python examples/gramps/replay.py gramps-6.0.8.tar.gz
python examples/gramps/fix/verify.py gramps-6.0.8.tar.gz
~~~

The scripts compile the complete Czech PO and exercise the original date, translation and display classes without starting the GUI. With an artificial object containing both X and O keys both templates can succeed. The real month definitions contain O and lack X. For the January–February example, the first endpoint fails, even though the second endpoint renders on its own.

The second script tests a one-byte **backport** of the [existing upstream correction](https://github.com/gramps-project/gramps/commit/4e7ae96676ebf81a9f4a351e87560305824e41cd). It checks all 12 × 12 combinations of start and end months with and without start and end days in six Gregorian display formats. In the two long-month formats, 1,152 failing outputs recovered. The other 2,304 outputs stayed identical. The assertions check consistency with that release's own forms. Later [upstream changes](https://github.com/gramps-project/gramps/commit/1db543dc6fe7da0d8ab82a932340614a5a7a0698) use a different form identifier and changed language data. Do not transplant the 6.0.8 edit into later catalogs. Linguistic quality, including the September form, was not independently certified.

## Catalog replay

In a separate Python 3.13 environment with the extension installed, these commands download pinned public release archives and read their PO members. Allow space for the archives and the reduced PO copies. No application in this corpus is installed or imported by these three scripts.

~~~sh
python -m pip install . "babel==2.19.0"
python examples/corpus/prepare.py catalog-cache/wheels
python examples/corpus/prepare_sdists.py catalog-cache/sdists
python examples/corpus/file_replay.py catalog-cache replay-results.json
~~~

The [recorded file summary](corpus/file-results.json) covers 4,156 PO files from 25 projects with PO data. Seventeen test fixtures were excluded. Of the remaining 4,139 inputs, 62 had reader errors and 185 entire provisional catalogs were skipped. Seven files yielded ten structural errors. Four of those ten belong to Nikola's custom renderer. The compiler also reported 37 message-level advisories. Counts depend on the pinned releases and parsing behavior. No estimate of general precision, recall or current project quality follows from these numbers.
