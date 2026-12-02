# Advising notes and search

BOA shows a student's advising history (notes, appointments, eForms) on a timeline and lets advisors search it. Notes written in BOA live in the `boac` database. Notes, appointments, and eForms from other systems are read-only and come from the data loch. **Search never queries the `boac` database. It runs only against the data loch.** BOA-authored rows get into the loch through SQS change messages.

## Note sources

| Source | Where it lives | Read via |
|--------|----------------|----------|
| BOA-authored notes (incl. peer advising notes and note comments) | `boac.notes` (`boac/models/note.py`, `Note`) | `get_native_boa_notes()` in `boac/merged/advising_note.py` |
| SIS notes | loch `sis_advising_notes` schema | `get_sis_advising_notes()` → `data_loch.get_sis_advising_notes()` |
| ASC, Data Science, E&I, EOP, History Dept notes | loch `boac_advising_asc`, `boac_advising_data_science`, `boac_advising_e_i`, `boac_advising_eop`, `boac_advising_history_dept` (see `fixtures/loch/loch.sql`) | `get_asc_advising_notes()`, `get_data_science_advising_notes()`, `get_e_i_advising_notes()`, `get_eop_advising_notes()`, `get_history_dept_advising_notes()` |
| SIS eForms (late drop, career program plan, reduced course load) | loch `sis_advising_notes.student_{late_drop,cpp_change,course_load}_eforms` | `get_sis_late_drop_eforms()` etc. in `advising_note.py` |
| Appointments (SIS, Calendly, YCBM) | loch `sis_advising_notes.advising_appointments`, `boac_advising_appointments.*` | `get_advising_appointments()` in `boac/merged/advising_appointment.py` |

`get_advising_notes(sid)` in `boac/merged/advising_note.py` merges every note source *and the three eForm types* into a single `notes_by_id` dict. All of them go through `note_to_compatible_json()`, so the frontend gets one shape. eForms carry an `eForm` key and `legacySource: 'SIS'`. E&I and EOP notes are stamped with `dept_code = ['ZCEEE']`.

Read state comes from `NoteRead` (`boac/models/note_read.py`, table `notes_read`). Its `note_id` is a **string** column, so one table holds both integer BOA ids and string loch ids. Appointments use `AppointmentRead` (`appointments_read`) the same way.

The student timeline is assembled in `put_notifications(student)` in `boac/api/util.py`, called from `boac/api/student_controller.py`. That function:

- splits the notes into `note` and `eForm` buckets
- nests notes that have a `parentNoteId` under their parent's `comments`
- attaches appointment and eForm comments through `_attach_external_comments()`

## BOA note tables (`boac` DB)

- `notes` (`Note`): key columns are `author_uid/name/role/dept_codes`, `subject`, `body`, `contact_type` (enum `note_contact_types`), `is_draft`, `is_private`, `set_date`, `sid`, `note_template_id`, `parent_note_id`, `peer_advising_department_id`, `deleted_at`. All deletes are soft (`deleted_at`).
- `note_topics` (`boac/models/note_topic.py`): stores the topic as a free string (`String(50)`), not as a foreign key to `topics`.
- `topics` (`boac/models/topic.py`) and `peer_advising_topics` (`boac/models/peer_advising_topic.py`): the curated pick-lists, managed by `boac/api/topic_controller.py`.
- `note_attachments` (`boac/models/note_attachment.py`): one row per attachment, holding `path_to_attachment` (an S3 key).
- `note_templates`, `note_template_topics`, `note_template_attachments` (`boac/models/note_template*.py`, `boac/api/note_templates_controller.py`): templates belong to their creator (`creator_id`) or to a peer advising department. `POST /api/note_template/create` works only on notes the caller authored (404 otherwise), and returns 400 if the note body tags a BOA user (`get_tagged_uids()`), since a template copies the body as-is. `POST /api/note_template/update` returns the same 400 for such a body The peer advising template create and update endpoints (`boac/api/peer_advising_note_templates_controller.py`) do the same. All four call `validate_no_user_tags_in_template()` in `boac/merged/user_tag.py`. The `templateAttachmentIds` sent with a note update are checked by `get_template_attachment_ids_from_http_post` (`boac/api/util.py`): each must belong to a template the user created or to one of their peer advising departments, else 404.
- `notes_read` (`NoteRead`).
- `user_tags` (`boac/models/user_tag.py`, `UserTag`): one row per BOA user tagged in a note or comment, with read, archived, and email-sent flags. A background job emails each tagged person once and then sets `email_notification_sent` (see the SES section of `.claude/docs/external-services.md`). `object_id` points to `notes.id` or `comments.id` depending on `object_type`; the generated `note_id` and `comment_id` columns exist only to carry the real foreign keys. Rows are written by the save-time tag check (see **Tag checks on save** below). `Note.delete()` soft-deletes the rows of the note and its comment-notes, and `Comment.soft_delete()` soft-deletes the rows of an appointment or eForm comment. All deletes are soft. `GET /api/user_tag/list` and `GET /api/user_tag/archived` (advisors and peer advisors) return one page of tags, newest first, set by `offset` (default 0) and `limit` (default 10, at most 100), plus `pageSize` (the `limit` used) and `totalCount` across all pages. They return each tag with its `object`: the note, appointment or eForm the tag sits in, with all its `comments`, in the same JSON as the student timeline (`get_user_tag_objects` in `boac/api/util.py`). For a tag in a comment, including a note comment, `object` is the parent record and `objectId`/`objectType` name the tagged comment. Appointments and eForms are looked up by id in the loch, and only for users with advising data access. `object` is `null` when the record is gone or the user can't read it. `PATCH /api/user_tag/<id>` takes `readByUser`, `archivedByUser`, or both, each `true` or `false`, and returns the updated tag plus `myUnreadMessageCount` (the same count `/api/profile/my` gives; archived tags don't count). Any other field, or a non-boolean value, is a 400. A user can change only their own tags; anyone else's tag, or a deleted one, gets a 404. It is BOA's only PATCH route.
- **Tagged names in API JSON:** every BOA note and comment response carries `taggedUsers`, `{uid: {name} | null}`, for the UIDs in its body that belong to BOA users (deleted users included). `null` means CalNet has no name, shown as `@Unknown user`. Other `@digits` text is not a tag and has no key. The map is `{}` when the body is hidden from the viewer (a private note for a non-CE3 advisor), and loch notes and eForms never get the key. The bodies themselves are unchanged. `get_tagged_users_by_body()` in `boac/merged/user_tag.py` resolves many bodies with one user query and one CalNet read, and costs nothing when no body has `@digits` text. List builders call it once per list: the student timeline (`get_native_boa_notes`, comments included), a note's comments (`get_boa_note_comments_as_compatible_json`), the peer advisor and department note lists and the notes-authored-by list (each names every note and its comments together, and passes `tagged_users_by_note_id` down), and `_attach_external_comments` for appointment and eForm comments. The student timeline therefore makes up to two lookups, one for BOA notes and one for appointment and eForm comments. A private note's `message` is hidden together with its `body` for advisors who can't read private notes. A single note or comment calls `get_tagged_user_names()` for its own body. `Comment.to_api_json` stays free of names, so the comments controller and `_external_comment_json` add the key. The notes zip and the peer advising notes CSV show `@Name` through `replace_tags_with_names()`. See `.claude/docs/csv-exports.md`.
- **User tags in bodies:** note and comment bodies store a tag as `@<UID>`. The rich text editor shows the tagged user's name by looking the UID up in `taggedUsers` (through `UserTagData` and `MentionUid` in `src/plugins/ckeditor/`). Tagging is on only in `EditBatchNoteModal` (not when editing a template), `EditAdvisingNote`, `EditPeerAdvisingNoteModal` and `EditComment`. Degree notes, templates and service announcements do not offer it. Because a template copies the note body as-is, `CreateNoteFooter` disables "Save as template" while the body has any `@<UID>` tag (`findUserTagUids()`) and shows a line beside it saying to remove the tags. Template editors have no tag picker, so there a tag is raw `@<digits>` text: `CreateNoteFooter` (in template editing) and `PeerAdvisingNoteTemplateModal` (when creating or editing) disable their save button while the body has any, and show `TEMPLATE_USER_TAG_HINT`. The template create and update endpoints reject such a body too. A tag glued to a neighboring word character, `@` or `/` (which the backend's `(?<![\w@/])@(\d+)\b` would misread) turns into plain name text in the editor and saves as that text, never as `@<UID>`.
- **Tag checks on save:** every save of a published note or comment runs `validate_tags()` from `boac/merged/user_tag.py` before writing, and `sync_tags()` after. A rejected tag is a 400 `UserTagValidationError` (`boac/api/errors.py`) with body `{message, invalidTags: [{uid, name, reason}]}`, and nothing is saved. `sync_tags()` creates a row per tagged user and soft-deletes rows for tags removed in the edit; a tag added back gets a new row. If it fails, it logs the note or comment id only and the save still succeeds. The check runs in `update_note` (draft autosaves skip it, so drafts record no tags; a batch publish with any tag is rejected as `batch_note`), `create_note_comment` and `update_note_comment` in `boac/api/util.py` (regular and peer endpoints), peer note create and update, and appointment and eForm comment create and update in `comments_controller.py`. Note comments are rows in `notes`, so their tags use `object_type='note'`; appointment and eForm comments use `'comment'`. When a published note turns private, `validate_tags_for_private_thread()` also checks its comments' tags and blocks the change if any tagged person couldn't read the note. The rules are listed under "Tag eligibility" in `.claude/docs/permissions.md`.
- **Tag lookup in the editor:** `RichTextEditor` asks `POST /api/users/taggable` after a 250 ms pause. Lookups are never cancelled, so a slow answer finishes even if the author clicks away or keeps typing, and answers are cached for a minute per context and typed text (reopening the same `@text` is instant). A late answer for anything but the latest lookup is dropped. While the caret is right after a bare `@` at the end of a line, the editor shows a gray italic "name" hint: a model marker (`user-tag-hint`, never saved) that `MentionUid` turns into a CSS class, drawn by `RichTextEditor`'s CSS with absolute positioning so the caret stays right after the `@`. A finished tag is a link-colored name on a pale-blue chip with a thin border (`.ck.ck-content .mention`), replacing CKEditor's default pink mention look.
- **Tag warning in the editor:** `RichTextEditor` checks its tags with `useUserTagValidation()` (`src/lib/use-user-tag-validation.ts`), which calls `POST /api/users/tags/validate` 300 ms after the tagged UIDs or the tag context change (so making a note private or adding a second student re-checks it). With no tags, or a note with no id yet, it sends nothing. The UIDs come from the stored body with the same pattern the backend uses (`findUserTagUids()`). The result is the editor's `invalidUserTags` model: `UserTagWarning.vue` lists each tag under the editor in a `role="alert"` region, with the reason text from `describeInvalidUserTagReason()`; the textbox gets `aria-invalid` and `aria-describedby` pointing at it; and `markInvalidUserTags()` (`src/plugins/ckeditor/user-tags.ts`) adds editing-only markers (`user-tag-invalid:*`, never saved) that `RichTextEditor`'s CSS draws as a wavy underline plus a warning sign. Removing a tag drops it from the list at once. Parents disable Publish or Save while the list isn't empty: the new-note, peer-note and inline editors keep it in the note store (`invalidUserTags`, read by `CreateNoteFooter` and `EditAdvisingNote`), and `EditComment` keeps its own. Draft saves (Update Draft, Save and Close Draft) stay enabled because drafts record no tags. A save the backend still rejects (400 with `invalidTags`) skips the error page (`src/lib/axios-utils.ts`); `updateAdvisingNote()` rejects with that error, and each save path puts `invalidTags` into the same list, so it shows the same warning. A publish that fails this way leaves the note a draft.
- **Tagged names in read-only views:** a note or comment shown outside the editor never shows a UID. `renderUserTags(body, taggedUsers)` (`src/lib/user-tags.ts`) turns each tag into `<span class="user-tag">@Name</span>` (the `.user-tag` chip in `global.css` matches the editor's), setting the name through the DOM so it stays escaped; a `null` entry or empty name shows `@Unknown user`, and `@digits` text that isn't in `taggedUsers` is left as typed. It is used by `AdvisingNote`, `AdvisingComments` (note, appointment and eForm comments) and `PeerAdvisingNoteDetails`. Summaries pass `taggedUsers` to `stripHtmlAndSummarize()` (`src/lib/note.ts`), which swaps the names in before stripping the HTML; `summarizeNoteForAcademicTimeline()` reads the note's own `taggedUsers`. That covers the collapsed timeline row, the peer notes table and the notifications list. Text that is never parsed as HTML (delete confirmations and the student timeline's search box, which therefore matches a tagged person's name, not their UID) uses `renderUserTagsAsText()`.

### Lifecycle (`boac/api/notes_controller.py`)

1. `POST /api/note/create_draft` (`create_draft_note`) calls `Note.create(is_draft=True, subject='')`. Admins and users with no advising department get a 403.
2. Autosave and edits go to `POST /api/notes/update` (`update_note`). A note is **published** when `isDraft` changes from true to false.
   - If it has more than one recipient SID (resolved from `sids`, `cohortIds`, and `curatedGroupIds` by `_get_sids_for_note_creation()`), `Note.create_batch()` inserts one row per SID with `json_populate_recordset` in chunks of 10000, and the draft is deleted.
   - Otherwise `Note.update()` publishes in place.
   - A published note can never go back to draft (400).
3. `DELETE /api/notes/delete/<id>` calls `Note.delete()`, which soft-deletes the note plus its attachments, topics, and child comment-notes.
4. `POST /api/note/apply_template` (`apply_template`) replaces the subject, body, topics, and attachments with the template's.

The "new note" flow has no create endpoint. It always starts as a draft. Peer advising notes are the exception: they are created directly, non-draft, by `POST /api/peer_advising/note/create` in `boac/api/peer_advising_notes_controller.py`.

### Drafts, privacy, and visibility

- **Drafts:** `_validate_sid()` in `note.py` allows a missing SID only while `is_draft`. Only the author can see a draft (`can_current_user_access_note()` in `advising_note.py`). Admins get every user's drafts from `GET /api/notes/my_drafts` (`Note.get_draft_notes(None)`). Drafts are never sent to SQS, so they never appear in search.
- **Private notes:** a user can read a private note's body and attachments only if `current_user.can_access_private_notes` is true. That flag is `canAccessPrivateNotes` in `boac/merged/user_session.py`, set for admins and CE3 (ZCEEE department) members. If the flag is false, `note_to_compatible_json()` returns `body = None` and `attachments = None`, and `download_attachment()` returns a 404. Only those same users can change `isPrivate` (`update_note`, 403 otherwise).
- **Peer advisors:** for a peer advisor, `can_current_user_access_note()` only returns true when the note has a `peer_advising_department_id` and the user holds the `peer_advisor` role there. Otherwise it returns `None`, so peer advisors cannot see regular advising notes. Editing is decided by `can_current_user_edit_note()`: the author, a peer advisor manager of the note's department, or the peer-advisor author.

## Comments: two separate systems

1. **Comments on BOA notes** are rows in `notes` with `parent_note_id` set.
   - Endpoints: `/api/note/add_comment`, `/api/note/edit_comment`, `/api/note/delete_comment/<id>` (admin only), plus the `/api/peer_advising/note/*_comment` equivalents.
   - Helpers: `create_note_comment()` and `update_note_comment()` in `boac/api/util.py`.
   - A comment inherits its parent's `is_private` and `sid`, and is stored with an empty `subject`.
2. **Comments on appointments and eForms** live in their own tables:
   - `comment_parents` (`boac/models/comment_parent.py`): `parent_type` is an enum (`appointment`, `course_load_eform`, `cpp_change_eform`, `late_drop_eform`) and `parent_id` is the loch's **string** id.
   - `comments` (`boac/models/comment.py`), `comment_attachments` (`comment_attachment.py`), and `comments_read` (`comment_read.py`).
   - Endpoints in `boac/api/comments_controller.py`: `POST /api/comments/create` (calls `CommentParent.find_or_create`), `POST /api/comments/update` (author only), `DELETE /api/comments/delete/<id>` (admin only).
   - Read state is handled by `record_external_comment_read_state()` and `mark_comments_read_for_parent()` in `boac/api/util.py`.

## Search architecture

### Write path: SQS change messages

`send(table, operation, rows)` in `boac/externals/sqs.py` posts one message per row to `AWS_SQS_QUEUE_URL`. The body is `{table, operation, row}`. `MessageGroupId` is `row['note_id']` for `note_topics` and `row['id']` for everything else. If the queue URL is unset, `send()` does nothing. Callers:

| Table | Operation | Sent from |
|-------|-----------|-----------|
| `notes` | `create` | `_create_notes()` (all non-draft creates) and `Note.update()` when publishing a draft |
| `notes` | `update` | `Note.update()` (non-draft), `Note.update_subject()` |
| `notes` | `delete` | `Note.delete()` (non-draft) |
| `note_topics` | `create` / `update` | `_add_topics_to_notes()`, `Note._update_note_topics()`. When a draft is published, its existing topics are queued as `create` |
| `comments` | `create` / `update` / `delete` | `Comment.create()`, `Comment.update()`, `Comment.soft_delete()` |

`Comment.to_sqs_json()` sends `comment_parent_id` set to the **loch parent id** (`CommentParent.parent_id`), not the `comment_parents` row id, and adds `parent_type`.

**User tags never reach search.** Every `body` sent to SQS goes through `UserTag.strip_tags_for_search()` (`boac/models/user_tag.py`), which removes each `@<UID>` whose UID has an `authorized_users` row (deleted users included). Without it, searching a colleague's UID would find every note or comment that tags them. Other `@digits` text stays in. The `boac` database keeps the full body. `Note.to_sqs_json()` and `Comment.to_sqs_json()` call it, and `_create_notes()` calls it once per batch because every row shares one body. The loch's copy of the body has no tags, so search snippets never show a UID.

The consumer (the "CDC handler") is not in this repo. Based on the fixture DDL in `fixtures/loch/loch.sql`, it maintains these tables in the loch schema named by `DATA_LOCH_BOA_CDC_SCHEMA` (default `boa_app_rds_data`):

- `advising_notes`, with `id` like `'boa-<n>'` and `boa_id` the integer note id (inferred)
- `advising_notes_search_index`, with columns `raw_text`, `fts_index`, and `age_days`
- `advising_note_topics`
- `advising_note_authors_index`
- `advising_appointment_comments` and its `_search_index`
- `eform_comments` and its `_search_index`

BOA keeps no search index of its own. There's no materialized view, background reindex job, or reindex endpoint; search reads only the loch tables above.

### Read path

`POST /api/search` (`search()` in `boac/api/search_controller.py`, `@advisor_required`) handles the student, course, note, appointment, and eForm search domains:

- **Notes:** `_notes_search()` → `search_advising_notes()` (`boac/merged/advising_search.py`) → `data_loch.search_advising_notes()`. This runs a UNION of BOA CDC notes and legacy `boac_advising_notes.advising_notes`, each joined to its `advising_notes_search_index`. Rank = exact `ILIKE` bonus (10) + `phraseto_tsquery` bonus (5) + `ts_rank_cd(websearch_to_tsquery)`, multiplied by a recency decay (half-life 365 days, weight 0.8).
  - Filters: `topic`, advisor (`advisorUid`/`advisorCsid`, or `departmentCodes` resolved to UIDs from `boac` dept tables), `studentCsid`, and dates.
  - Results with an id starting `boa-` are parsed as local notes in `_parse_note_search_results()`.
  - Legacy results take the advisor name from the loch row (`advisor_first_name`, `advisor_last_name`); Nessie fills these in when it indexes SIS notes, so parsing makes no CalNet lookup. Legacy notes match the "your department" filter on the row's `advisor_uid` or `created_by`. The UI sends both `advisorCsid` and `advisorUid` for an author filter, including "Posted by you". The server doesn't look a UID up from a CSID: a request with only `advisorCsid` matches legacy rows by SID and excludes BOA-authored notes and appointment comments, which carry a UID and no SID (`data_loch.search_advising_notes()` and `search_advising_appointments()` add `FALSE` to their BOA criteria). eForm search takes no advisor filter. A SIS note on the student timeline gets its author `name` and `uid` the same way (`data_loch.get_sis_advising_notes()` joins the indexed notes table).
  - **Author role and department on the timeline:** `get_advising_notes()` and `get_advising_appointments()` call `add_advisor_attributes()` (`boac/merged/advisor_attributes.py`) once per timeline. It runs one `data_loch.get_advisor_attributes()` query on `advisor_attributes` and fills in missing `name`, `role` (`title` for appointments), `departments` (named via `BERKELEY_DEPT_CODE_TO_NAME`) and `email`, matching by UID or SID. It never overwrites a value already present, such as the role and departments BOA stores on its own notes. An advisor missing from `advisor_attributes` is left without them, and the frontend (`AuthorDetails.vue`, `AdvisingAppointment.vue`) makes no CalNet request to make up for it. `get_ycbm_advising_appointments()` takes `advisor_uid` and `advisor_sid` from the indexed `advising_appointments` table, where Nessie resolved them from the booking's advisor email, so YCBM advisors are matched like the rest. The timeline's "department" filter reads the filled-in `departments`, so legacy items now match it.
- **Appointments:** `_appointments_search()` → `advising_appointment.search_advising_appointments()` → `data_loch.search_advising_appointments()`. This is a UNION of `boa_app_rds_data.advising_appointment_comments` with the loch `advising_appointments` and their search indexes. Appointments are skipped when a top-level `departmentCodes` param is present. Parsing makes no CalNet lookup: a legacy appointment's `advisor` carries only `name`, `sid` and `uid` from the loch row (YCBM and Calendly rows keep the booking system's advisor name), while a BOA comment's `advisor` also carries `role` and `deptCodes` from its own row.
- **eForms:** `_eform_search()` → `advising_eform.search_advising_eforms()` → `data_loch.search_eforms()`. This is a UNION of `eform_comments` with `sis_advising_notes.student_eforms`. Results have `kind` set to `eform` or `commentOnEform`.
- All three go through `data_loch.search_advising()`, which runs a COUNT query first (and skips the page query when the count is 0), then a paged `candidates`/`page` CTE. `limit` is capped at 150. The search phrase first goes through `clean_websearch_phrase()` (`boac/lib/util.py`), which normalizes whitespace and drops leading hyphens so that `-word` never excludes results; quoted phrases and `or` still work. A phrase that cleans down to nothing returns no results. The exact-text ranking bonus uses an `ILIKE` pattern built with `escape_like()`, so `%` and `_` in the phrase match literally.
- **Peer advising search:** `POST /api/search/peer_advising_notes` → `search_advising_notes(peer_advising_department_id=...)` → `data_loch.search_peer_advising_notes()`. It returns note ids, then reloads the full ORM `Note` objects and their comments from the `boac` DB with `Note.find_peer_notes_and_comments_by_ids()`, because the frontend edits them directly.
- **Advisor autocomplete:** `GET /api/search/advisors/find_by_name` → `match_local_note_authors_by_name()` (CDC `advising_note_authors_index`), plus legacy note authors and appointment advisors.
- **Snippets:** `search_result_text_snippet()` in `boac/lib/util.py` builds the HTML snippet for notes, appointments, eForms, and comments. It matches by stem and shows `NOTES_SEARCH_RESULT_SNIPPET_PADDING` words on either side of the best match. The best match is the longest run of words that matches the query in order and holds at least two non-stop words. With no such run, it's the spot where the most distinct non-stop query terms appear together (ties go to the earliest). Stop words (Postgres's English list) are bolded only inside a phrase match, unless the query is all stop words. All output is HTML-escaped, because the frontend renders snippets with `v-html`.

## Attachments

- **Upload:** `put_attachment_to_s3()` in `boac/lib/util.py` writes to bucket `DATA_LOCH_S3_ADVISING_NOTE_BUCKET` under `DATA_LOCH_S3_BOA_NOTE_ATTACHMENTS_PATH/YYYY/MM/DD/YYYYMMDD_HHMMSS_<filename>`. `get_attachment_filename()` strips that timestamp prefix for display.
- **Download:** `GET /api/notes/attachment/<id>` (`download_attachment`) streams the file through `s3.stream_object()`. Non-integer ids are legacy SIS or EOP attachments (`_get_legacy_attachment_stream`).
- **Allowed types:** an *allowlist*, not an exclude list. It is `NOTES_ATTACHMENTS_ALLOWED_TYPES` in `config/default.py`, grouped by label (documents, txt/csv, images, eml).
  - The server checks it in `get_note_attachments_from_http_post()` (`boac/api/util.py`) and returns 400 when a file has no extension or a disallowed one.
  - The list is exposed to the frontend as `allowedAttachmentTypes` (`boac/api/config_controller.py`) and checked there by `isAllowedAttachmentType()` in `src/lib/note.ts`.
- **Limit:** at most `NOTES_ATTACHMENTS_MAX_PER_NOTE` (10) attachments per note.

## Frontend

| Location | Role |
|----------|------|
| `src/api/notes.ts`, `peer-advising-notes.ts`, `comments.ts`, `note-templates.ts`, `topics.ts`, `appointments.ts`, `search.ts` | API clients |
| `src/stores/note-edit-session/index.ts` (`useNoteStore`) | Create/edit modal state: `mode` (one of `VALID_MODES`: `createBatch`, `createNote`, `editDraft`, ...), `model`, `recipients`, `autoSaveJob` |
| `src/stores/note-edit-session/note-edit-session-utils.ts` | `scheduleAutoSaveJob()` (interval from `config.notesDraftAutoSaveInterval`), `updateAdvisingNote()`, `exitSession()` |
| `src/components/note/` | `EditAdvisingNote.vue`, `AdvisingNote.vue`, `AdvisingNoteAttachments.vue`, `PrivacyPermissions.vue`, `BatchNote*.vue`, `eform/`, `template/` |
| `src/components/comment/AdvisingComments.vue` | Appointment and eForm comments |
| `src/components/search/` | `AdvancedSearch*.vue`, `AdvisingNoteSnippet.vue`, `AppointmentSnippet.vue`, `EformSnippet.vue`, `CommentSnippet.vue` |
| `src/views/SearchResults.vue`, `DraftNotes.vue`, `PeerAdvisorSearch.vue` | Pages |
| `src/components/student/profile/academic-timeline/` | Student timeline |

## Gotchas

- **Search reads only the loch.** A note saved in BOA is searchable only after the CDC consumer processes its SQS message. In tests, `fake_aws` in `tests/conftest.py` provides a moto queue but no consumer, so seed the loch yourself with `refresh_loch_note_search_index()`, `refresh_loch_appointment_search_index()`, or `refresh_loch_eform_search_index()` in `tests/util.py`.
- **Every write path must call `sqs.send`.** If you add a code path that changes a published note, topic, or comment and skip `sqs.send`, the search index silently drifts. Attachment changes are not queued at all.
- **"Comment" means two things.** On a note it is a `notes` row with `parent_note_id`. On an appointment or eForm it is a row in `comments`/`comment_parents`. Read state is split the same way (`notes_read` vs `comments_read`).
- **Private notes never appear in general note search.** `data_loch.search_advising_notes()` filters `NOT a.is_private`, even for CE3 users. Peer advising search has no such filter.
- **Date filters:** `UCBCONVERSION` legacy rows and YCBM appointments are filtered on `created_at` (for YCBM, the start time); everything else on `updated_at`. YCBM appointments have no `updated_at`.
- **`parse_search_phrases()` returns terms from a set,** so term order is not stable.
- **Template and batch notes share S3 objects.** They reuse the same S3 key across many `note_attachments` rows. Attachment deletes are soft only, so never delete the S3 object.
