# Babel brace check

A Python extension for teams shipping gettext catalogs. It checks whether translated `str.format` templates refer to arguments the source can supply. The companion compiler verifies one catalog and replaces its published MO only after a clean check and readback.

A typo in a translation can turn an ordinary configuration warning into a failed documentation build. On Sphinx 9.2.0 we reproduced six such failures in ten HTML builds. A separate process-local workaround allowed all ten builds to finish while preserving the warnings. [Run the application checks](examples/README.md) or inspect the [recorded results](examples/results.json).

## Install and test

From this directory, inside an isolated Python environment, run

~~~sh
python -m pip install . pytest
python -m pytest tests
python examples/demo/reproduce.py --expect fixed
~~~

The demo checks four cases by compiling real PO files and loading the resulting translations. It expects two child processes to report errors and exits successfully if every observation matches. The 65 tests passed with Babel 2.17.0, 2.18.0 and 2.19.0. These runs cover the same test cases.

## Publish one catalog

Save the following example as UTF-8 `messages.po`.

~~~po
msgid ""
msgstr ""
"Language: zh_CN\n"
"Content-Type: text/plain; charset=UTF-8\n"

#, python-brace-format
msgid "Order {order_id} is ready."
msgstr "订单 {orderid} 已备好。"
~~~

~~~sh
babel-brace-check --json messages.po
babel-brace-compile -l zh_CN -o messages.mo messages.po
~~~

Both commands detect the unknown name `orderid` and return 1. Any existing `messages.mo` stays in place. Change `orderid` to `order_id` and rerun. The compiler writes a temporary file next to the chosen output, loads it with Python gettext, then replaces the named MO. Use an existing output directory. Input errors return 2.

* Add `--warnings-as-errors` to block advisory findings after reviewing your catalog. `--include-fuzzy` also **publishes** provisional translations when compiling.
* The installed Babel entry point participates in `Message.check()`, `Catalog.check()` and `pybabel compile`. Standard `pybabel compile` keeps its own behavior and can still write a bad MO when returning an error. Use the companion compiler for replacement protection.
* Remove the extension with `python -m pip uninstall babel-brace-check`. Avoid loading a duplicate checker in the same environment.

## Limits demonstrated by real releases

* Unknown argument names, out-of-range indices, invalid conversions, mixed numbering and malformed braces can be detected without executing the translation. A missing argument can be intentional, so the CLI requests review.
* The checker cannot establish which dictionary keys exist on an application object. In Gramps 6.0.8 a Czech month inflection looks syntactically valid and still raises `KeyError`. The [release replay](examples/README.md#gramps-608) verifies a known upstream correction against actual month definitions.
* Babel may infer a Python flag on a custom template. JavaScript-only locations, dollar templates and mixed percent syntax can downgrade problems to warnings. An explicitly tagged literal source can lose its flag inside Babel. The standalone commands also inspect the original PO flags. An untagged literal may go unchecked.
* Plural forms may consolidate arguments. Type-dependent formatting, omitted values, lookup order, translation quality and user-facing intent still need call-site review. Babel's own percent checker can reject some otherwise valid date format changes.

## Scope and attribution

Independent implementation and AI-assisted testing for the problem tracked in [Babel #333](https://github.com/python-babel/babel/issues/333). The project owner commissioned the work. Codex agents implemented the extension, exercised release builds and independently checked counterexamples. Existing reports, software and upstream changes remain credited to their authors. No upstream approval, human language review or package-index release is claimed. The example scripts use public releases fetched separately. No third-party catalogs are bundled.
