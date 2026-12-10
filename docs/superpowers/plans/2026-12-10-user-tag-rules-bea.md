# User Tag Rules BEA Tests Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `bea/tests/test_user_tag_rules.py`, browser tests for tag sync on save, the invalid-tag warning and its rules, picker parsing, and the template block.

**Architecture:** One new pytest class, `TestUserTagRules`, runs in order against a live BOA. A CE3 advisor (the **writer**) tags an L&S advisor (the **tagged user**). It checks what the writer sees in the editor and what lands in `user_tags`. New page helpers go in `CreateNoteModal`, so `StudentPage` and the peer pages inherit them. A new DB reader in `boa_utils` sees soft-deleted tag rows.

**Tech Stack:** Python, pytest, Selenium, SQLAlchemy `text()` queries (BEA conventions in `bea/CLAUDE.md`).

**Spec:** `docs/superpowers/specs/2026-12-10-user-tag-rules-bea-design.md`

## Global Constraints

- **No commits.** Leave every change uncommitted for the developer to review (root `CLAUDE.md`). This replaces the usual commit step at the end of each task.
- **No real people.** No real names, SIDs or UIDs in code, comments or log lines you add. Users come from BEA config at run time. Raw `@digits` text uses the made-up number `@1234567`.
- **License header.** The new `.py` file starts with the Regents header, `Copyright ©2026`.
- **Comments:** one or two plain sentences where intent isn't obvious.
- **Don't touch `bea/tests/test_user_tag.py`.**
- **Running BEA needs the developer's QA sign-in.** The implementer never enters credentials. Every "Run" step marked *(developer)* is run by the developer, as in:
  ```bash
  cd bea && USERNAME=<uid> PASSWORD=<password> pytest -vvv tests/test_user_tag_rules.py -k "<name>" --browser chrome --headless false
  ```
  Only run `pytest` with `-k` on the tests from the start of the file through the task's last test. The class runs in order, so later tests depend on earlier ones.
- **Implementer-side checks after every task:**
  ```bash
  python -m py_compile bea/tests/test_user_tag_rules.py bea/pages/create_note_modal.py bea/test_utils/boa_utils.py bea/config/bea_test_config.py
  ```
  ```bash
  tox -e lint-py
  ```
  Expected: no output from `py_compile`, and lint passes.
- **Wait for conditions, not fixed times.** The tag lookup fires after a 250 ms pause and the tag check after 300 ms. Wait for the condition you need (`wait_for_user_tag_warning`, the dropdown state). Never assert right after typing.

## Review Focus

1. **Leftovers from an earlier run** (old tags, the writer's old drafts) shift row counts. Expected: setup clears both users' tags and deletes the writer's drafts, and every DB assertion filters by this run's note or comment id. Test: Task 1's `test_setup` does both.
2. **Asserting the warning before the 300 ms check returns** is flaky. Expected: tests wait for the warning count, then read it. Test: Task 2's `wait_for_user_tag_warning` is the only path tests use to read the warning.
3. **No CalNet name cached for a user** makes the picker unable to find them. Expected: setup logs both users in, then calls `set_user_calnet_name` for each, and fails loudly if a name is missing. Test: Task 1's `test_setup`.
4. **QA has no YCBM or Calendly appointment** for the configured students. Expected: test 7 skips with a reason rather than crashing at import. Test: in Task 3, `test_appt_comment_delete_soft_deletes_tag` calls `pytest.skip` when `appt is None`.
5. **One failure cascading** through every later test. Expected: each group creates its own note, so a failure in sync doesn't break the warning tests. Test: Tasks 3–6 each make their own `Note`.

---

### Task 1: Config, soft-delete-aware tag reader, and test setup

**Files:**
- Modify: `bea/config/bea_test_config.py`: add `user_tag_rules()` next to `user_tagging()` (around line 445).
- Modify: `bea/test_utils/boa_utils.py`: add `get_all_user_tags()` after `get_user_tags()` (around line 945).
- Create: `bea/tests/test_user_tag_rules.py`

**Interfaces:**
- Produces:
  - `BEATestConfig.user_tag_rules(self) -> None`. Sets `self.dept = Department.ZCEEE`, the writer as `self.advisor`, `self.students`, and `self.test_students`. Shape: `set_base_configs(dept=Department.ZCEEE, opts={'include_inactive': True})` then `set_test_students(count=app.config['MAX_NOTES_OR_APPTS_STUDENTS_COUNT'], opts={'appts': True})`.
  - `boa_utils.get_all_user_tags(user) -> list[UserTag]`. Same columns as `get_user_tags`, plus `deleted_at` mapped to `deleted_date`. It has no `archived_by_user` or `deleted_at` filter, and is newest first (`created_at DESC, id DESC`).
  - Class attributes on `TestUserTagRules`, used by every later task:
    - `test` (the writer's `BEATestConfig`), `writer = test.advisor`.
    - `tagged_config = BEATestConfig()` with `tagged_config.user_role_l_and_s(test)`, and `tagged = tagged_config.advisor`.
    - `student = test.students[0]` (after a shuffle) and `second_student = test.students[1]`.
    - `appt_student` and `appt`: the first YCBM or Calendly appointment among `test.test_students`, found the same way `test_user_tag.py` does at lines 61–69. Both are `None` if there isn't one.

- [ ] **Step 1: Add `get_all_user_tags` and `user_tag_rules`** as specified above.
- [ ] **Step 2: Create the test file** with the license header, the class attributes above, and:

```python
def test_setup(self):
    # Logging each user in caches their CalNet name, which the picker matches on.
    for user in [self.tagged, self.writer]:
        self.homepage.load_page()
        self.homepage.dev_auth(user)
        boa_utils.set_user_calnet_name(user)
        boa_utils.delete_user_tags(user)
        if user is self.tagged:
            self.homepage.log_out()
    # The writer stays logged in. Old drafts would collide with test 6's draft.
    self.homepage.click_draft_notes()
    self.draft_notes_page.delete_all_drafts()
    assert self.writer.uid != self.tagged.uid
```

- [ ] **Step 3: Implementer checks** (`py_compile` and `tox -e lint-py`). Expected: clean.
- [ ] **Step 4 (developer): Run `-k test_setup`.** Expected: PASS, and `bea/bea.log` shows a ZCEEE writer and an L&S tagged user.

---

### Task 2: Editor helpers for the dropdown, the warning, and template hints

**Files:**
- Modify: `bea/pages/create_note_modal.py`. Add to the `# User tags` section after `visible_user_tags` (line 124), and the hint to the `# TEMPLATES` section.
- Modify: `bea/pages/peer_advisor_manager_page.py`. Add the peer hint locator under `# NOTE TEMPLATES`.
- Modify: `bea/pages/student_page_advising_note.py`. Add `is_save_note_edit_enabled` next to `click_save_note_edit` (line 514).

**Interfaces:**
- Produces, on `CreateNoteModal`:
  - `USER_TAG_DROPDOWN = By.XPATH, '//ul[@role="listbox"][starts-with(@id, "user-tag-listbox-")]'`
  - `type_user_tag_text(self, textbox_loc, text: str) -> None`. Types `text` with `type_chars` and picks no option.
  - `is_user_tag_dropdown_open(self) -> bool`
  - `user_tag_dropdown_message(self) -> str | None`. Waits for any `li.user-tag-message` reading `Searching…` to change, then returns that row's text, or `None` if there are only options.
  - `replace_editor_text(self, textbox_loc, text: str) -> None`. Clears the editor and types `text` (`remove_chars_and_send_keys`). Tests use it to remove tags, since retyping the body drops every chip.
  - `user_tag_warning_id(self, textbox_loc) -> str | None`. The id in the textbox's `aria-describedby` that ends with `-user-tag-warning`, or `None`.
  - `user_tag_warning_items(self, textbox_loc) -> list[str]`. The stripped text of each `li` under that id, or `[]` when there's no id or no list.
  - `wait_for_user_tag_warning(self, textbox_loc, count: int) -> list[str]`. Polls `user_tag_warning_items` until there are `count` items, then returns them. Uses `utils.get_short_timeout()` and raises `TimeoutException` otherwise.
  - `is_textbox_aria_invalid(self, textbox_loc) -> bool`. True when `aria-invalid` is `"true"`.
  - `TEMPLATE_USER_TAG_HINT = By.ID, 'template-user-tag-hint'`
  - `is_save_as_template_enabled(self) -> bool`
- Produces, on `PeerAdvisorManagerPage`:
  - `PEER_TEMPLATE_USER_TAG_HINT = By.ID, 'peer-advising-note-template-user-tag-hint'`
  - `is_save_peer_template_enabled(self) -> bool`
- Produces, on `StudentPageAdvisingNote`:
  - `is_save_note_edit_enabled(self) -> bool`

- [ ] **Step 1: Add the helpers** above. No assertions in page classes (`bea/CLAUDE.md`).
- [ ] **Step 2: Implementer checks.** Expected: clean.

These helpers are exercised by Tasks 3–6. There's no separate run.

---

### Task 3: Tag sync on save (spec tests 1–7)

**Files:** Modify `bea/tests/test_user_tag_rules.py`.

**Interfaces:** Consumes Task 1's attributes and `get_all_user_tags`. Consumes Task 2's `replace_editor_text`. Uses the existing `create_note_with_user_tag`, `click_edit_note_button`, `save_note_edit`, `add_comment_with_user_tag`, `delete_comment`, `delete_note`, `click_save_as_draft`, `add_appt_comment_with_user_tag` and `delete_appt_comment`.

Add a module-level helper:

```python
def _tag_rows(user, object_id):
    return [t for t in boa_utils.get_all_user_tags(user) if t.object_id == str(object_id)]
```

Use `sync_note = Note({'advisor': writer})`, with `subject = f'Tag sync {utils.get_test_identifier()}'` and `body = f'Tag sync body {test.test_id}'`.

- [ ] **Step 1: Write the tests.**
  - `test_publish_creates_tag`: load `student`, then `create_note_with_user_tag(sync_note, tagged)`. Expect `len(_tag_rows(tagged, sync_note.record_id)) == 1` and that row's `deleted_date is None`.
  - `test_remove_tag_on_edit`: expand, edit, `replace_editor_text(NOTE_BODY_TEXT_AREA, sync_note.body)`, `save_note_edit`. Expect exactly 1 row, with `deleted_date is not None`.
  - `test_re_add_tag_on_edit`: edit, `enter_user_tag(NOTE_BODY_TEXT_AREA, tagged)`, save. Expect 2 rows. The newest has `deleted_date is None` and its `id` differs from the older row's. The older row is still deleted.
  - `test_delete_comment_soft_deletes_tag`: `add_comment_with_user_tag(sync_note, comment, tagged)`, find `comment_id` as `test_user_tag.py` does at line 114, then `delete_comment`. Expect the comment's row to have `deleted_date is not None`.
  - `test_delete_note_soft_deletes_tags`: `delete_note(sync_note)`. Expect every `_tag_rows(tagged, sync_note.record_id)` row to have `deleted_date is not None`.
  - `test_draft_records_no_tag`: a new note with subject `f'Tag draft {utils.get_test_identifier()}'`. Enter the subject and body, call `enter_user_tag`, then `click_save_as_draft()` and `set_new_note_id(draft)`. Expect `_tag_rows(tagged, draft.record_id) == []`.
  - `test_publish_draft_creates_tag`: reopen the draft the way `bea/tests/test_note_draft.py` does, then `click_save_new_note()`. Expect 1 active row for `draft.record_id`.
  - `test_appt_comment_delete_soft_deletes_tag`: `pytest.skip('No YCBM or Calendly appointment among test students')` if `appt is None`. Otherwise load `appt_student`, `show_appts`, `expand_item(appt)`, `add_appt_comment_with_user_tag`, find the comment id (`test_user_tag.py` line 222), then `delete_appt_comment`. Expect the row with `object_type == 'comment'` and that id to have `deleted_date is not None`.
- [ ] **Step 2: Implementer checks.** Expected: clean.
- [ ] **Step 3 (developer): Run `-k "test_setup or test_publish_creates_tag or test_remove_tag_on_edit or test_re_add_tag_on_edit or test_delete_comment_soft_deletes_tag or test_delete_note_soft_deletes_tags or test_draft_records_no_tag or test_publish_draft_creates_tag or test_appt_comment_delete_soft_deletes_tag"`.** Expected: all PASS, or the appointment test SKIPPED with its reason.

---

### Task 4: Invalid-tag warning and rules (spec tests 8–10)

**Files:** Modify `bea/tests/test_user_tag_rules.py`.

**Interfaces:** Consumes Task 2's `wait_for_user_tag_warning`, `user_tag_warning_id`, `is_textbox_aria_invalid`, `type_user_tag_text`, `user_tag_dropdown_message`, `is_save_note_edit_enabled` and `replace_editor_text`. Uses the existing `click_create_note_batch`, `add_students_to_batch`, `remove_students_from_batch`, `is_save_note_button_enabled`, `PRIVATE_RADIO`, `UNIVERSAL_RADIO`, `click_cancel_new_note` and `confirm_delete_or_discard`.

Copy the exact warning text from `src/lib/user-tags.ts`:

```python
BATCH_REASON = f"{tagged.full_name} can't be tagged in a note sent to more than one student"
PRIVATE_REASON = f"{tagged.full_name} can't read private notes"
```

Build these after `test_setup` has set `full_name`, as properties or inside the tests, not at class load. In Tasks 4–6, `loc` means `self.student_page.NOTE_BODY_TEXT_AREA`, the first CKEditor textbox on the page, which is the one being edited.

- [ ] **Step 1: Write the tests.**
  - `test_batch_warning`:
    1. `click_create_note_batch()`, then add `student` with `add_students_to_batch(batch, [student])` (`batch = NoteBatch({'advisor': writer})`).
    2. Enter the subject and body, then `enter_user_tag(NOTE_BODY_TEXT_AREA, tagged)`.
    3. Add `second_student`.
    4. Expect `wait_for_user_tag_warning(loc, 1) == [BATCH_REASON]`, `is_textbox_aria_invalid(loc)` true, `user_tag_warning_id(loc)` not `None`, and `not is_save_note_button_enabled()`.
  - `test_batch_warning_clears`: `remove_students_from_batch(batch, [second_student])`. Expect `wait_for_user_tag_warning(loc, 0) == []`, the textbox not `aria-invalid`, and Publish enabled. Then `click_cancel_new_note()` and `confirm_delete_or_discard()`.
  - `test_private_warning`:
    1. `create_note_with_user_tag(private_note, tagged)` (`private_note = Note({'advisor': writer})`, with its own subject).
    2. Expand it, edit it, and click `PRIVATE_RADIO`.
    3. Expect `wait_for_user_tag_warning(loc, 1) == [PRIVATE_REASON]` and `not is_save_note_edit_enabled()`.
  - `test_private_warning_clears_when_public`: click `UNIVERSAL_RADIO`. Expect 0 warnings and Save enabled.
  - `test_private_save_after_removing_tag`: click `PRIVATE_RADIO`, then `replace_editor_text(loc, private_note.body)`. Expect 0 warnings. Then `save_note_edit`. Expect the single row for `private_note.record_id` to have `deleted_date is not None`.
  - `test_self_not_suggested`: open a new note, then `type_user_tag_text(loc, f' @{writer.full_name}')`. Expect `user_tag_dropdown_message() == f"No one you can tag matches '{writer.full_name}'."`, and `user_tag_option_loc(writer)` not present. Then cancel and discard.
- [ ] **Step 2: Implementer checks.** Expected: clean.
- [ ] **Step 3 (developer): Run `-k "test_setup or test_batch_warning or test_batch_warning_clears or test_private_warning or test_private_warning_clears_when_public or test_private_save_after_removing_tag or test_self_not_suggested"`.** Expected: all PASS.

---

### Task 5: Picker parsing (spec tests 11–13)

**Files:** Modify `bea/tests/test_user_tag_rules.py`.

**Interfaces:** Consumes Task 2's `type_user_tag_text` and `is_user_tag_dropdown_open`. Uses `user_tag_option_loc`.

Derive the tagged user's first and last name by splitting `tagged.full_name` on whitespace: `first = parts[0]`, `last = parts[-1]`.

- [ ] **Step 1: Write the tests.** Each one creates its own note, `picker_note_n`, on `student`.
  - `test_reverse_order_finds_user`: type `f' @{last} {first}'` and click `user_tag_option_loc(tagged)`. Save. Expect 1 active row for the note.
  - `test_space_after_at_is_not_a_tag`: type `f' @ {first}'`. Expect `not is_user_tag_dropdown_open()` after `utils.get_short_timeout()`. Save. Expect `_tag_rows(tagged, note.record_id) == []`.
  - `test_double_space_ends_tag`: type `f' @{first}'`, wait for `is_user_tag_dropdown_open()`, then type `f'  {last}'` (two spaces). Expect the dropdown closed. Save. Expect no rows for the note.
- [ ] **Step 2: Implementer checks.** Expected: clean.
- [ ] **Step 3 (developer): Run `-k "test_setup or test_reverse_order_finds_user or test_space_after_at_is_not_a_tag or test_double_space_ends_tag"`.** Expected: all PASS.

---

### Task 6: Templates (spec tests 14–16)

**Files:** Modify `bea/tests/test_user_tag_rules.py`.

**Interfaces:** Consumes Task 2's `TEMPLATE_USER_TAG_HINT`, `is_save_as_template_enabled`, `PEER_TEMPLATE_USER_TAG_HINT` and `is_save_peer_template_enabled`. Uses the existing `create_template`, `click_edit_template`, `UPDATE_TEMPLATE_BUTTON`, `delete_template`, `click_note_templates_tab`, `CREATE_PEER_TEMPLATE_BTN`, `enter_peer_template_name` and `click_cancel_peer_template`. Uses `NoteTemplate` from `bea/models/notes_and_appts/note_template.py`.

- [ ] **Step 1: Write the tests.**
  - `test_tagged_note_cannot_be_template`:
    1. Open a new note, enter the subject and body, and `enter_user_tag(loc, tagged)`.
    2. Expect `not is_save_as_template_enabled()` and `TEMPLATE_USER_TAG_HINT` visible.
    3. `replace_editor_text(loc, body)`. Expect the button enabled and the hint gone.
  - `test_template_edit_blocks_raw_tag`:
    1. From the same untagged note, `create_template(template, note)` with a title from `utils.get_test_identifier()`.
    2. `click_edit_template(template)`, then `type_user_tag_text(loc, ' @1234567')`.
    3. Expect `UPDATE_TEMPLATE_BUTTON` disabled and `TEMPLATE_USER_TAG_HINT` visible.
    4. Clear the text with `replace_editor_text`. Expect it enabled.
    5. Clean up with `delete_template(template)`.
  - `test_peer_template_blocks_raw_tag`:
    1. Find an active peer advising manager in the writer's peer department with `boa_utils.get_peer_advisors()`, filtered to the manager role.
    2. If there's none, `pytest.skip('No peer advising manager in the test department')`.
    3. Log in as the manager, `load_page`, `click_note_templates_tab`, and click `CREATE_PEER_TEMPLATE_BTN`. Enter a name, then type `' @1234567'` into the body.
    4. Expect `not is_save_peer_template_enabled()` and `PEER_TEMPLATE_USER_TAG_HINT` visible.
    5. Cancel without saving, and log out.
- [ ] **Step 2: Implementer checks.** Expected: clean.
- [ ] **Step 3 (developer): Run `-k "test_setup or test_tagged_note_cannot_be_template or test_template_edit_blocks_raw_tag or test_peer_template_blocks_raw_tag"`.** Expected: PASS, or the peer test SKIPPED with its reason.

---

### Task 7: Full run and final checks

- [ ] **Step 1: Run the repo checks** (root `CLAUDE.md`). Expected: all pass. Run `nvm use` first if the Node checks complain about `crypto`.
  ```bash
  tox -e lint-py
  ```
  ```bash
  tox -e lint-vue
  ```
  ```bash
  tox -e build-vue
  ```
- [ ] **Step 2: Check the diff for personal data.** Run `git diff` and `git status`. Confirm no real names, SIDs or UIDs, that only the four modified BEA files plus the new test file changed, and that `test_user_tag.py` is untouched.
- [ ] **Step 3 (developer): Run the whole file.** Expected: all PASS, with at most the two documented skips.
  ```bash
  cd bea && USERNAME=<uid> PASSWORD=<password> pytest -vvv tests/test_user_tag_rules.py --browser chrome --headless false
  ```
