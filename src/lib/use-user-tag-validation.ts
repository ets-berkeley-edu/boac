import {debounce} from 'lodash'
import {computed, onBeforeUnmount, watch} from 'vue'
import type {Ref} from 'vue'
import type {InvalidUserTag, TagContext} from '@/lib/types'
import {findUserTagUids} from '@/lib/user-tags'
import {validateUserTags} from '@/api/user-tags'

// How long the author must pause before the tags are checked, so typing or toggling options doesn't send a request per keystroke.
const VALIDATION_DELAY_MS = 300

type UserTagValidationOptions = {
  // The stored body ("@<UID>" tags), read on every change.
  body: () => string | null | undefined,
  // Where the author is writing, the same context the tag autocomplete sends.
  context: () => TagContext | null | undefined,
  // False turns the check off, e.g. for note templates, which carry no tags.
  enabled: () => boolean,
  // The tags the backend would reject. This check writes it, and a parent may also write it from a failed save's 400.
  invalidTags: Ref<InvalidUserTag[]>
}

// Keeps invalidTags in step with the editor, so the author learns a tag isn't allowed before pressing Publish or Save.
// It asks POST /api/users/tags/validate whenever the tagged UIDs or the context change, after a short pause. With no
// tags it sends nothing. A tag the author removes leaves the list at once, without waiting for the server.
export function useUserTagValidation(options: UserTagValidationOptions) {
  const uids = computed<string[]>(() => options.enabled() ? findUserTagUids(options.body()) : [])
  // Bumped on every new check and on unmount, so a slow answer for an older body or context is dropped.
  let token = 0

  const setInvalidTags = (invalidTags: InvalidUserTag[]) => {
    // Skip a no-op write: replacing an empty list with another would re-render the alert region for nothing.
    if (invalidTags.length || options.invalidTags.value.length) {
      options.invalidTags.value = invalidTags
    }
  }

  const validate = debounce((uidsToCheck: string[], context: TagContext) => {
    const requestToken = ++token
    validateUserTags(uidsToCheck, context).then(invalidTags => {
      if (requestToken === token) {
        // Names come from the server, so they match the warning a save would return.
        setInvalidTags(invalidTags)
      }
    }).catch(() => {
      // A failed check blocks nothing. The save checks the tags again, and a rejected save shows the same warning.
    })
  }, VALIDATION_DELAY_MS)

  // Drop a removed tag from the warning straight away, so taking it out re-enables Publish without waiting for a request.
  watch(uids, current => {
    const remaining = options.invalidTags.value.filter(tag => current.includes(tag.uid))
    if (remaining.length !== options.invalidTags.value.length) {
      options.invalidTags.value = remaining
    }
  })

  // A string key, so the check reruns only when the tagged UIDs or the context actually change, not on every keystroke.
  const validationKey = computed(() => JSON.stringify({context: options.context(), uids: uids.value}))
  watch(validationKey, () => {
    const context = options.context()
    if (!uids.value.length || !context || !hasLocator(context)) {
      // Nothing to check: no tags, or the note has no id yet. Cancel anything pending so a late answer can't bring back a warning.
      validate.cancel()
      token++
      setInvalidTags([])
      return
    }
    validate(uids.value, context)
  }, {immediate: true})

  onBeforeUnmount(() => {
    validate.cancel()
    token++
  })
}

// The backend needs exactly one locator. A new note's id can be NaN until its draft is created, and JSON sends NaN as
// null, so treat it as missing rather than send a request the backend will reject.
function hasLocator(context: TagContext): boolean {
  const isId = (value: unknown) => typeof value === 'number' && Number.isFinite(value)
  return isId(context.noteId) || isId(context.parentNoteId) || isId(context.peerAdvisingDepartmentId)
    || (!!context.commentParentType && context.commentParentId !== undefined && context.commentParentId !== null)
}
