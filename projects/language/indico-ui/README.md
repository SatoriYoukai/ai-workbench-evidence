# Respect excluded category IDs in event creation

The event creation dialog can offer to book a room in a category that an administrator excluded from these suggestions. With a free room, an ordinary user who can book it may still see “Would you like to book it?” The same issue affects the pre-booking prompt. This finding concerns the suggestion shown in the dialog. It establishes no change in booking permissions, no automatic reservation and no observed production incident.

## What the patch changes

[The patch](respect-excluded-category-ids.patch) checks membership directly in the array of numeric category IDs. The server supplies a list such as `[17, 42]`. The selected category is a separate object such as `{"id": 42, "title": "Seminars"}`. The dialog already extracts the selected ID. Reading an additional `.id` from a number yields `undefined`, which parses to `NaN` and never equals 42. A direct membership check also preserves zero as a valid ID.

On a match, the existing early return hides the availability message, resets the booking field to false and skips the availability lookup for that update. The other eligibility checks stay in place. The match is exact and does not extend an exclusion to descendant categories.

## Evidence in both versions

I compared the [Indico 3.3.15 wheel](https://files.pythonhosted.org/packages/f6/d0/bfed6eed7d9b745aa1dde5569006e5e291980c1621e315d3349f139bb0ad/indico-3.3.15-py3-none-any.whl) with [commit 0dab0c3](https://github.com/indico/indico/tree/0dab0c37edfbc5cbec718749341dedf518483278). The release manifest maps `module_events.creation.js` to `module_events.creation.f7f55a01.bundle.js`. Line 1, columns 3920–3972 of that shipped file contain the faulty lookup. Its embedded source map provides the original JavaScript. The only difference from the main snapshot in that source file is the copyright year.

1. The [room booking settings form](https://github.com/indico/indico/blob/0dab0c37edfbc5cbec718749341dedf518483278/indico/modules/rb/client/js/modules/admin/SettingsPage.jsx#L296-L307) describes suppressing a suggestion in selected categories.
2. The [creation controller](https://github.com/indico/indico/blob/0dab0c37edfbc5cbec718749341dedf518483278/indico/modules/events/controllers/creation.py#L157-L166) extracts integer IDs. The [template](https://github.com/indico/indico/blob/0dab0c37edfbc5cbec718749341dedf518483278/indico/modules/events/templates/forms/event_creation_form.html#L126-L135) serializes that list directly. The [initial category field](https://github.com/indico/indico/blob/0dab0c37edfbc5cbec718749341dedf518483278/indico/modules/categories/fields.py#L57-L58) and [category picker](https://github.com/indico/indico/blob/0dab0c37edfbc5cbec718749341dedf518483278/indico/web/client/js/jquery/widgets/jinja/category_picker_widget.js#L71-L81) each supply the selected category as an object.
3. The [dialog](https://github.com/indico/indico/blob/0dab0c37edfbc5cbec718749341dedf518483278/indico/modules/events/client/js/creation.js#L175-L225) compares these different shapes when the room, time or category changes. For a free, bookable room, the [response handler](https://github.com/indico/indico/blob/0dab0c37edfbc5cbec718749341dedf518483278/indico/modules/events/client/js/creation.js#L260-L270) shows the [booking prompt](https://github.com/indico/indico/blob/0dab0c37edfbc5cbec718749341dedf518483278/indico/web/templates/forms/location_widget.html#L84-L106).

## Verification

[Verification data](verification.json) records archive hashes, the release asset mapping, 30 matching line ranges across 20 files and the exact patch checks. I ran `git -c core.autocrlf=false apply --check`, applied the patch and reversed it on isolated copies of both sources. The changed bytes matched the intended replacement and each reversal restored the original bytes. The patch targets source trees. An installed wheel serves generated assets and would require a rebuild from patched source.

Run `node examples.mjs` to reproduce the six independent array examples. They assume a free room and a user with booking rights. Eligibility summarizes the existing room, time, time-zone and recurrence checks. These are predicted prompt states, with no application execution or network traffic.

| Excluded IDs | Selected ID | Otherwise eligible | Before | After |
| --- | ---: | :---: | :---: | :---: |
| [17, 42] | 42 | Yes | Show | Hide |
| [17, 42] | 17 | Yes | Show | Hide |
| [17, 42] | 7 | Yes | Show | Show |
| [] | 42 | Yes | Show | Show |
| [0] | 0 | Yes | Show | Hide |
| [17, 42] | 7 | No | Hide | Hide |

An integration test in a maintainer's development environment could select a free room in category 7, wait for the prompt, then switch to 42 and verify that the prompt disappears and the booking field becomes false. Switching back to 7 should restore the normal availability flow. A second case should open the dialog with 42 already selected and then select the room. No event submission is needed. These browser checks remain unrun. The patch leaves scheduling of earlier asynchronous responses unchanged.
