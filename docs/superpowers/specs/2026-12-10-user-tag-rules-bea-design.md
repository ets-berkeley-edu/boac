# BEA tests for user tag rules (groups 1–4)

## Why

The tagging work (BOAC-6844, 6846, 6847, 6849, 6852, 6873, 6874) has no BEA coverage beyond the happy path. `test_user_tag.py` tags people and exercises the Messages page, but nothing checks that tags sync when notes change, that ineligible tags are blocked in the editor, how the picker parses what's typed, or that templates refuse tags.

## Goals

- Cover tag sync on save, the invalid-tag warning and rules, picker parsing, and the template block, end to end in the browser.
- Assert both what the author sees and what lands in `user_tags`.

## Non-goals (later rounds)

- Read-only views and summaries, search, exports, and peer advising (groups 5–7).
- The `deleted_user` rule. Testing it would mean deleting a real QA user.
- Peer rule 6 (`outside_peer_department`).

## Anti-goals

- Don't change or reorder `test_user_tag.py`. Its Messages-page flow depends on exact inbox counts.
- No real names, SIDs or UIDs in code or comments. Users come from BEA config at run time, and any raw `@digits` text is a made-up number.

## Approaches

| | Approach | Trade-off |
|---|---|---|
| **A (chosen)** | New `bea/tests/test_user_tag_rules.py` with its own `user_tag_rules()` config | Leaves the Messages-page flow alone and can run on its own. Repeats a little setup. |
| B | Extend `test_user_tag.py` | Reuses its notes, but deleting and untagging shifts the inbox counts later tests depend on. It also has no CE3 writer. |
| C | Spread across `test_note_mgmt`, `test_note_batch`, `test_note_privacy`, `test_note_template` | Matches the one-file-per-feature habit, but tag setup is needed in four places and coverage is scattered. |

The developer picked A.

## Setup

- `BEATestConfig.user_tag_rules()`:
  - The **writer** is a CE3 (ZCEEE) advisor, so private notes are possible.
  - The **tagged user** is an advisor with advising-data access who isn't CE3 (L&S, as in `test_note_privacy`). They can read ordinary notes but not private ones, which triggers the `private_note` rule.
  - Two students for the batch case, plus one student with a YCBM or Calendly appointment for the appointment-comment case.
- `test_setup` logs both users in once and caches their CalNet names (`boa_utils.set_user_calnet_name`) so the picker can find them. It also clears their old tags (`boa_utils.delete_user_tags`).

## Tests, in run order

### Tag sync on save (BOAC-6849)

1. Publish a note that tags the tagged user. One active `user_tags` row exists.
2. Edit the note, remove the tag, and save. That row gets a `deleted_date`, and the tagged user has no active row for the note.
3. Edit again, tag them again, and save. A new row with a new id is created, and the old row stays deleted.
4. Add a comment that tags them, then delete the comment. The comment's row gets a `deleted_date`.
5. Delete the note. Every row for the note and its comments is soft-deleted, and the tagged user's Messages page no longer lists it.
6. Save a draft that tags them. No row is created. Publish the draft, and one row is created.
7. Tag them in an appointment comment, then delete the comment. Its row (`object_type='comment'`) gets a `deleted_date`.

### Invalid-tag warning and rules (BOAC-6846, 6852, 6847)

8. **Batch.** Open the batch modal with one student and tag the tagged user. Then add the second student:
   - The warning lists the person with the batch reason.
   - The textbox has `aria-invalid="true"`, and its `aria-describedby` points at the warning.
   - Publish is disabled.

   Remove the second student, and the warning clears and Publish is enabled again. Discard the note.
9. **Private.** Edit a published note that tags the tagged user and choose Private. The warning shows the private-note reason and Save is disabled. Switch back to non-private and the warning clears. Then go private again, remove the tag, and save. The note saves as private and the tag row is deleted.
10. **Self.** Typing `@` and the writer's own name shows no option for the writer.

### Picker parsing (BOAC-6873, 6874)

11. Typing the tagged user's last name, then their first name, finds and tags them.
12. A space right after `@` (`@ Name`) never opens the dropdown. The saved note creates no tag row.
13. Two spaces inside the name (`@First  Last`) close the dropdown. The text saves as plain text, with no tag row.

### Templates (BOAC-6844)

14. In a new note with a tag, "Save as template" is disabled and `#template-user-tag-hint` is shown. Remove the tag, and the button is enabled again.
15. Edit an existing template and type raw `@` plus made-up digits into the body. The update button is disabled and the hint is shown. Remove the text, and the button is enabled again.
16. In the peer advising template modal, raw `@digits` text disables Save and shows `#peer-advising-note-template-user-tag-hint`. This test needs a peer manager. The builder chooses how to get one and may drop it if QA has none, and says so.

## New helpers

- `pages/create_note_modal.py`:
  - The warning region (`#<editor-id>-user-tag-warning`) and its list items.
  - The textbox's `aria-invalid` and `aria-describedby`.
  - Whether the tag dropdown is open.
  - Removing a finished tag from the editor.
  - Typing raw text without picking an option.
  - The two template-hint locators.
- `test_utils/boa_utils.py`: a way to read `user_tags` rows including soft-deleted ones, with `deleted_date`, if `get_user_tags` filters them out.

## Left to the builder

- How to remove a tag chip in CKEditor reliably (select it and press Backspace, or similar).
- Waits for the 300 ms validation debounce and the 250 ms lookup pause. Wait for the condition you need, not a fixed sleep.
- Whether test 7 reuses the appointment-finding loop in `test_user_tag.py` or moves it into a shared helper.

## Done means

- `pytest bea/tests/test_user_tag_rules.py` passes against QA.
- `tox -e lint-py` is clean.
