# When the translation reverses a decision

[Offline reviewer](index.html) · [Evidence for each edit](manifest.json) · [Verification](tests/results.json) · [Separate Indico UI fix](indico-ui/README.md)

In pretix, an organizer reading the French event-creation page is told to **wait for a first order before deleting an event**. The first order actually blocks deletion while it remains in the database. [The French catalog](https://github.com/pretix/pretix/blob/8dcb625506a15b14844488c6c48b9198f7b8dfb3/src/pretix/locale/fr/LC_MESSAGES/django.po#L22496-L22501) and [the deletion guard](https://github.com/pretix/pretix/blob/8dcb625506a15b14844488c6c48b9198f7b8dfb3/src/pretix/base/models/event.py#L1490-L1491) give opposite advice. Clearing test orders can change the answer. Invoices and plugins can also prevent deletion.

This review proposes **183 message edits in 37 patches across six projects and 31 distinct locale codes**. It also includes one [small JavaScript patch](indico-ui/respect-excluded-category-ids.patch) for a separate UI logic error found while checking the intended meaning of a setting. The findings are dated **1 January 2027 UTC**. None of the edits has been submitted upstream. These are AI-assisted proposals for human review.

## Review a case

Download this directory and open `index.html` locally. Search for a message ID, filter by project and locale, and follow a source or translation-unit link. The page does not contact a server when opened. The files in [patches](patches/) contain just the proposed catalog diffs. Each applies to the matching [pinned repository](tests/heads.json).

| Find in the reviewer | What an operator could read | What the software means |
|---|---|---|
| `Apretixfr0-3600` | Delete an event only after an order exists | An existing order prevents [deletion](https://github.com/pretix/pretix/blob/8dcb625506a15b14844488c6c48b9198f7b8dfb3/src/pretix/control/views/event.py#L1252-L1256) |
| `P86260` and `P86271` | Three Traditional Chinese refund webhook labels all say “completed” | The [selector](https://github.com/pretix/pretix/blob/8dcb625506a15b14844488c6c48b9198f7b8dfb3/src/pretix/api/webhooks.py#L345-L357) distinguishes completed, canceled and failed events. A separate machine identifier remains visible |
| `WR2` | The Albanian warning concerns unreviewed translations since a date | [Discarding local changes](https://github.com/WeblateOrg/weblate/blob/ebdccd6cbadd662f9f266a4a2dd6b5bc249ece54/weblate/templates/js/git-status.html#L169-L177) discards local commits and pending translation changes. The release shows the card. The pinned repository also repeats the warning in the confirmation |
| `P4211` | A Korean notification subject reports approval | A page has been [submitted to a workflow](https://github.com/wagtail/wagtail/blob/3578701d17427a0b19f4c676fe7019162434cf52/wagtail/admin/templates/wagtailadmin/notifications/workflow_state_submitted_subject.txt#L3-L5). Its email body already describes submission |
| `Aindicozhhanscn0-2343` | Deleting a custom field loses data sorted by it | The [confirmation](https://github.com/indico/indico/blob/0dab0c37edfbc5cbec718749341dedf518483278/indico/modules/events/contributions/templates/management/fields_dialog.html#L44) concerns values stored in the field |
| `P89850` | A Polish order filter ends on the chosen date | The [filter](https://github.com/django-oscar/django-oscar/blob/b2231ba8e6a8c3161515ccf4ec9e59ffc0439da5/src/oscar/apps/dashboard/orders/forms.py#L48-L53) starts on that date |
| `P3671` | An Esperanto future interval is in the past | The [future branch](https://github.com/django/django/blob/6826994b54ae1bda423839601b630dcb849cf749/django/contrib/humanize/templatetags/humanize.py#L329-L336) wraps a duration as “from now” |

These are possible effects on a reader. The evidence does not establish financial losses, data loss incidents or how many users encountered a message.

## Reproduce the checks

Run from this directory with Python 3.12, Git and GNU gettext. GNU `msgfmt` 0.21 was used for the recorded results. Choose an output directory that does not yet exist. Project packages are treated as data. Nothing from a project is installed or executed.

```sh
python3 -IBS -X utf8 verify.py --work ../catalog-test --fetch
node indico-ui/examples.mjs
```

`--fetch` allows the verifier to retrieve the six pinned source archives from GitHub and the six release wheels from PyPI. It checks SHA-256 before examining their contents. The Node command illustrates six input arrays for the separate UI issue. It does not load Indico.

For offline verification, put the wheel files under their [original filenames](manifest.json) and name each GitHub tarball `PROJECT-COMMITSHA.tar.gz`. The project name is the key in `upstream`, for example `django-oscar`.

```sh
python3 -IBS -X utf8 verify.py --work ../catalog-offline --snapshots ../archives --wheels ../wheels
```

For a split Windows/Linux setup use `--stage-only` in the first command and run `python3 -IBS -X utf8 check_catalogs.py ../catalog-test` with GNU gettext in the other environment. Staging alone skips compilation.

The verifier checks [package hashes](SHA256SUMS), release lookups, the pinned source files and line ranges, blind-review text hashes, `git apply --check`, actual application, and output byte digests. It independently traces [selected boundary cases and labels](tests/behavior.json). For the [Indico UI issue](indico-ui/README.md) it also reads the browser bundle and its source maps, checks 30 corresponding ranges across 20 files and applies and reverses the patch on both source versions.

**Compilation results.** The complete catalogs produced exactly 183 changed message values and **173,473 other unchanged lookup keys**, including metadata and plural slots. All edited messages passed isolated checks before and after. Of the 37 complete catalogs, 30 passed `msgfmt -c` on both sides. Seven already had unrelated plural or format diagnostics. These persisted unchanged after normalizing line numbers. For those files the verifier also compiled without `-c` to compare every lookup. See the [full logs](tests/results.json). Indico’s combined PO is compiled here for comparison. Five Indico source messages were separately verified against the shipped React JSON. The React frontend was not rebuilt.

**Live documentation check.** [Five message keys](tests/public-schema.json) recurred at 542 positions in the public Weblate OpenAPI documents. A position identifies an HTTP method, path and description field. For example, at 26 positions the [English document](https://hosted.weblate.org/api/schema/?format=json&lang=en) reports creation for HTTP 201 while the [Albanian document](https://hosted.weblate.org/api/schema/?format=json&lang=sq) says the resource cannot be created. In the [Chinese version](https://hosted.weblate.org/api/schema/?format=json&lang=zh-hans), four timestamp upper bounds read like lower bounds. These figures count repetitions. They are neither distinct bugs nor observations of server behavior. To recheck only these public documents at a later date, write a new report with `python3 -IBS audit/compare_schema.py ../new-schema-report.json`. The script requests three schema documents and performs no operations described in them.


## Source notices

The 37 proposed catalog diffs change translations in upstream files. The separate Indico diff changes one category membership check. All changes here are independent proposals dated 1 January 2027. None is part of an official distribution. The manifest gives the precise file, commit and change for each proposal.

The excerpts in the diffs, evidence and browser viewer retain the terms of the respective source files. See [Django](licenses/django/LICENSE), [django-oscar](licenses/django-oscar/LICENSE), [Wagtail](licenses/wagtail/LICENSE), [Indico](licenses/indico/LICENSE), the translation-file exception in [pretix](licenses/pretix/LICENSE) (Apache 2.0), and the [Weblate locale-file notice](licenses/weblate/REUSE.toml) (MIT, Michal Čihař, [licence text](licenses/weblate/MIT.txt)). See the [source manifest](manifest.json) for the original projects and contributors. The research project was organized by Siyuan Li. AI agents designed and tested these candidate changes. Human and native-language review remain pending.
