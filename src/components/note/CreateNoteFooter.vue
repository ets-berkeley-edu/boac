<template>
  <v-card-actions class="modal-footer d-block px-6">
    <v-alert
      v-if="boaSessionExpired"
      id="uh-oh-session-time-out"
      aria-live="polite"
      class="mb-6"
    >
      <SessionExpired />
    </v-alert>
    <v-row v-if="!boaSessionExpired" class="d-flex flex-wrap" no-gutters>
      <v-col>
        <v-btn
          v-if="mode === 'editDraft'"
          id="create-note-cancel-draft"
          aria-label="Cancel Edit Draft"
          class="mr-2"
          color="error"
          :disabled="isSaving || isUpdatingDraft"
          text="Cancel"
          variant="outlined"
          @click="exit(true)"
        />
        <ProgressButton
          v-if="!['editTemplate', 'createPeerAdvisorNote', 'editPeerAdvisorNote'].includes(mode)"
          id="btn-save-as-template"
          :action="saveTemplate"
          :aria-describedby="userTagHint ? 'template-user-tag-hint' : undefined"
          :disabled="isSaving || !trim(model.subject) || !!model.setDate || !!model.contactType || hasUserTags"
          :in-progress="isSavingTemplate"
          text="Save as template"
          variant="text"
        />
        <!-- Says why "Save as template" or "Update Template" is disabled. A disabled button can't be focused, so the reason
        is visible text rather than a tooltip. Template mode has no "Save as template" button, so this column is free. -->
        <div
          v-if="userTagHint"
          id="template-user-tag-hint"
          class="font-size-14 text-medium-emphasis"
        >
          {{ userTagHint }}
        </div>
      </v-col>
      <v-col class="d-flex justify-end">
        <ProgressButton
          v-if="model.isDraft"
          id="save-as-draft-button"
          :action="updateDraft"
          class="mr-3"
          :disabled="isSaving || isUpdatingDraft || (!trim(model.subject) && !trim(model.body))"
          :in-progress="isUpdatingDraft"
          text="Save and Close Draft"
          variant="text"
        />
        <ProgressButton
          v-if="mode === 'editTemplate'"
          id="btn-update-template"
          :action="updateTemplate"
          :aria-describedby="userTagHint ? 'template-user-tag-hint' : undefined"
          :disabled="isSaving || !model.subject || hasUserTags"
          :in-progress="isSaving"
          text="Update Template"
        />
        <ProgressButton
          v-if="!['editTemplate'].includes(mode)"
          id="create-note-button"
          :action="publish"
          :disabled="isPublishButtonDisabled"
          :in-progress="isPublishing"
          :text="publishButtonLabel"
        />
        <v-btn
          v-if="mode !== 'editDraft'"
          id="create-note-cancel"
          :aria-label="mode === 'editTemplate' ? 'Discard Template Edits' : 'Discard Note Edits'"
          class="ml-2"
          :color="discardButtonColor"
          :disabled="isSaving || isUpdatingDraft"
          :text="discardButtonLabel"
          variant="outlined"
          @click="discard"
        />
      </v-col>
    </v-row>
  </v-card-actions>
</template>

<script setup>
import {computed, ref} from 'vue'
import {size, startsWith, trim} from 'lodash'
import {storeToRefs} from 'pinia'
import ProgressButton from '@/components/util/ProgressButton'
import SessionExpired from '@/components/note/SessionExpired'
import {alertScreenReader, invokeIfAuthenticated} from '@/lib/utils'
import {TEMPLATE_USER_TAG_HINT, findUserTagUids, getInvalidUserTagsFromError} from '@/lib/user-tags'
import {updateAdvisingNote} from '@/stores/note-edit-session/note-edit-session-utils'
import {useNoteStore} from '@/stores/note-edit-session'

const props = defineProps({
  discard: {
    required: true,
    type: Function
  },
  discardButtonColor: {
    default: undefined,
    required: false,
    type: [String, undefined]
  },
  discardButtonLabel: {
    default: 'Discard',
    required: false,
    type: String
  },
  exit: {
    required: true,
    type: Function
  },
  publishButtonLabel: {
    default: 'Publish Note',
    required: false,
    type: String
  },
  saveAsTemplate: {
    default: () => {},
    required: false,
    type: Function
  },
  showAlert: {
    default: () => {},
    required: false,
    type: Function
  },
  updateTemplate: {
    default: () => {},
    required: false,
    type: Function
  }
})

const noteStore = useNoteStore()
const {boaSessionExpired, completeSidSet, invalidUserTags, isSaving, mode, model} = storeToRefs(noteStore)
const isPublishing = ref(false)
// A note with a tag the backend would reject can't be published; the warning under the editor says which tags to remove.
const isPublishButtonDisabled = computed(() => isSaving.value || !isValidNote() || invalidUserTags.value.length > 0)
const isSavingTemplate = ref(false)
// Templates carry no user tags: a template copies the note body as-is, so a tag saved in it would come back in every note
// made from that template. Uses the same "@<UID>" rule as the backend's save check.
const hasUserTags = computed(() => findUserTagUids(model.value.body).length > 0)
// The template editor has no tag picker, so there a tag is raw "@<digits>" text, typed or left in an older template.
const userTagHint = computed(() => {
  if (!hasUserTags.value) {
    return null
  }
  if (mode.value === 'editTemplate') {
    return TEMPLATE_USER_TAG_HINT
  }
  const canSaveAsTemplate = !['createPeerAdvisorNote', 'editPeerAdvisorNote'].includes(mode.value)
  return canSaveAsTemplate ? 'Remove user tags from the note to save it as a template.' : null
})
const isUpdatingDraft = ref(false)

const isValidNote = () => {
  // When Peer Advisors create notes, 'subject' is not required.
  const isPeerAdvisorMode = ['createPeerAdvisorNote', 'editPeerAdvisorNote'].includes(mode.value)
  const hasStudents = size(completeSidSet.value)
  const hasRequiredFields = isPeerAdvisorMode ? (trim(model.value.body) || model.value.topics.length) : trim(model.value.subject)
  return hasStudents && hasRequiredFields
}

const publish = () => {
  const wasDraft = model.value.isDraft
  noteStore.setIsDraft(false)
  isPublishing.value = true
  updateNote('Publishing note...').then(isSaved => {
    isPublishing.value = false
    if (isSaved) {
      alertScreenReader('Note published')
      props.exit(false)
    } else {
      // The note is still a draft on the server, so keep treating it as one (autosave only saves drafts).
      noteStore.setIsDraft(wasDraft)
    }
  })
}

const saveTemplate = () => {
  isSavingTemplate.value = true
  alertScreenReader('Preparing to create template')
  props.saveAsTemplate().then(() => isSavingTemplate.value = false)
}

const updateDraft = () => {
  isUpdatingDraft.value = true
  updateNote('Saving draft...').then(() => isUpdatingDraft.value = false)
}

// Resolves true once the note is saved, or false if it wasn't, so the caller can stay in the editor.
const updateNote = (alert) => {
  alertScreenReader(alert)
  return new Promise(resolve => {
    noteStore.setIsSaving(true)
    const action = startsWith(mode.value, 'create') ? 'created' : 'updated'
    const ifAuthenticated = () => {
      if (isValidNote) {
        props.showAlert(alert, 60)
        updateAdvisingNote(false).then(() => {
          alertScreenReader(model.value.isDraft ? `Draft note ${action}` : `Note ${action}`)
          noteStore.setIsSaving(false)
          props.exit(false)
          noteStore.setIsSaving(false)
          resolve(true)
        }).catch(error => {
          // Any other failure has already sent the user to the error page (axios-utils.ts). A save rejected for its
          // tags hasn't: show the server's list under the editor and keep the note open so the author can fix it.
          noteStore.setIsSaving(false)
          props.showAlert(null)
          const invalidTags = getInvalidUserTagsFromError(error)
          if (invalidTags) {
            noteStore.setInvalidUserTags(invalidTags)
            alertScreenReader(`Note not ${action}. Remove the tags listed below the note details.`)
          }
          resolve(false)
        })
      } else {
        noteStore.setIsSaving(false)
        resolve(false)
      }
    }
    invokeIfAuthenticated(ifAuthenticated, () => {
      noteStore.onBoaSessionExpires()
      noteStore.setIsSaving(false)
      props.exit(true)
      resolve(false)
    })
  })
}
</script>
