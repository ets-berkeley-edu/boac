<template>
  <div>
    <v-dialog
      v-if="mode"
      id="edit-batch-note-modal"
      v-model="dialogModel"
      :aria-hidden="noteStore.isSecondModalOpen"
      aria-labelledby="dialog-header-note"
      :fullscreen="$vuetify.display.width < 750"
      :inert="noteStore.isSecondModalOpen"
      persistent
      scrollable
      @after-enter="afterModalShown"
    >
      <v-card
        id="new-note-modal-container"
        class="modal-content"
        max-width="75rem"
        width="90vw"
      >
        <div>
          <CreateNoteHeader :exit="discardRequested" />
          <v-card-text class="modal-body">
            <Transition
              v-if="['createBatch', 'editDraft'].includes(mode)"
              class="mb-3"
              name="batch-transition"
            >
              <div v-show="mode !== 'editTemplate'">
                <BatchNoteFeatures :discard="discardRequested" />
              </div>
            </Transition>
            <div>
              <label
                id="create-note-subject-label"
                for="create-note-subject"
                class="font-size-16 font-weight-bold"
              >
                Subject
              </label>
              <v-text-field
                id="create-note-subject"
                :model-value="model.subject"
                aria-label="Note Subject"
                class="mt-1"
                color="primary"
                :disabled="isSaving || boaSessionExpired"
                maxlength="255"
                type="text"
                autocomplete="on"
                @input="setSubjectPerEvent"
              />
              <!-- The editor reads enableUserTags only at setup, so switching in place to template editing must remount it. -->
              <RichTextEditor
                id="note-details"
                :key="mode === 'editTemplate' ? 'template' : 'note'"
                :disabled="isSaving || boaSessionExpired"
                :enable-user-tags="mode !== 'editTemplate'"
                :initial-value="model.body || ''"
                label="Note Details"
                :on-value-update="noteStore.setBody"
                :show-advising-note-best-practices="true"
                :on-toggle-popover="toggleFocusLock"
                :tagged-users="model.taggedUsers"
                :user-tag-context="userTagContext"
                :invalid-user-tags="invalidUserTags"
                @update:invalid-user-tags="noteStore.setInvalidUserTags"
              />
            </div>
            <div class="py-3">
              <AdvisingNoteTopics :topics="topics" />
              <PrivacyPermissions v-if="contextStore.currentUser.canAccessPrivateNotes" class="mt-4" />
              <TransitionGroup v-if="mode !== 'editTemplate'" name="batch-transition">
                <div key="0" class="pt-4">
                  <ContactMethod :is-peer-advising="!!noteStore.model.peerAdvisingDepartmentId" />
                </div>
                <div key="1" class="pt-4">
                  <ManuallySetDate container-id="new-note-modal-container" />
                </div>
              </TransitionGroup>
              <AdvisingNoteAttachments
                :add="addNoteAttachments"
                :attachments="noteStore.model.attachments"
                class="pt-5"
                :disabled="!!(noteStore.isSaving || noteStore.boaSessionExpired)"
                :note="noteStore.model"
                :remove="removeAttachmentByIndex"
              />
            </div>
            <v-alert
              v-if="alert"
              id="alert-in-note-modal"
              :model-value="alert && !!dismissAlertSeconds"
              class="font-weight-bold w-100 mb-2"
              color="info"
              density="comfortable"
              variant="tonal"
            >
              <div class="d-flex">
                <div v-if="isSaving" class="mr-2">
                  <v-icon :icon="mdiSync" spin />
                </div>
                <div>{{ alert }}</div>
              </div>
              <template #close>
                <v-btn
                  id="note-modal-alert-close-btn"
                  aria-label="Dismiss alert"
                  density="comfortable"
                  :icon="mdiCloseCircle"
                  size="large"
                  variant="text"
                  @click.prevent="dismissAlert"
                />
              </template>
            </v-alert>
          </v-card-text>
          <CreateNoteFooter
            :discard="discardRequested"
            discard-button-color="error"
            :exit="exit"
            :save-as-template="saveAsTemplate"
            :show-alert="showAlert"
            :update-template="updateTemplate"
          />
        </div>
      </v-card>
    </v-dialog>
    <AreYouSureModal
      v-model="showDiscardNoteModal"
      :function-cancel="cancelDiscardNote"
      :function-confirm="discardNote"
      modal-header="Discard unsaved note?"
    />
    <CreateTemplateModal
      v-model="showCreateTemplateModal"
      :cancel="cancelCreateTemplate"
      :create="createTemplate"
      :on-hidden="() => noteStore.setIsSaving(false)"
    />
    <AreYouSureModal
      v-model="showDiscardTemplateModal"
      :function-cancel="cancelDiscardTemplate"
      :function-confirm="discardTemplate"
      modal-header="Discard unsaved template?"
    />
  </div>
</template>

<script setup>
import {concat, filter, size, trim, xor, xorBy} from 'lodash'
import {mdiCloseCircle, mdiSync} from '@mdi/js'
import {computed, onBeforeUnmount, ref, watch} from 'vue'
import {storeToRefs} from 'pinia'
import AdvisingNoteAttachments from '@/components/note/AdvisingNoteAttachments'
import AdvisingNoteTopics from '@/components/note/AdvisingNoteTopics'
import AreYouSureModal from '@/components/util/AreYouSureModal'
import BatchNoteFeatures from '@/components/note/BatchNoteFeatures'
import ContactMethod from '@/components/note/ContactMethod'
import CreateNoteFooter from '@/components/note/CreateNoteFooter'
import CreateNoteHeader from '@/components/note/CreateNoteHeader'
import CreateTemplateModal from '@/components/note/CreateTemplateModal'
import ManuallySetDate from '@/components/note/ManuallySetDate'
import PrivacyPermissions from '@/components/note/PrivacyPermissions'
import RichTextEditor from '@/components/util/RichTextEditor'
import {addAttachments, createDraftNote, getNote, removeAttachment} from '@/api/notes'
import {
  alertScreenReader,
  invokeIfAuthenticated,
  pluralize,
  putFocusNextTick,
  stripHtmlAndTrim,
  toggleModalBackgroundDisabled
} from '@/lib/utils'
import {createNoteTemplate, getMyNoteTemplates, updateNoteTemplate} from '@/api/note-templates'
import {
  disableFocusLock,
  enableFocusLock,
  exitSession,
  isAutoSaveMode,
  scheduleAutoSaveJob,
  setNoteRecipient,
  setSubjectPerEvent,
  updateAdvisingNote
} from '@/stores/note-edit-session/note-edit-session-utils'
import {useContextStore} from '@/stores/context'
import {useNoteStore} from '@/stores/note-edit-session'
import {getTopicsForNotes} from '@/api/topics.js'

const props = defineProps({
  initialMode: {
    required: true,
    type: String
  },
  noteId: {
    default: undefined,
    required: false,
    type: Number
  },
  onClose: {
    default: () => {},
    required: false,
    type: Function
  },
  sid: {
    default: undefined,
    required: false,
    type: String
  }
})

const contextStore = useContextStore()
const noteStore = useNoteStore()

// invalidUserTags lives in the store, which CreateNoteFooter also reads, so Publish is blocked while a tag would be rejected.
const {boaSessionExpired, completeSidSet, invalidUserTags, isSaving, mode, model, noteTemplates} = storeToRefs(noteStore)
const alert = ref(undefined)
// eslint-disable-next-line vue/require-prop-types
const dialogModel = defineModel()
const dismissAlertSeconds = ref(undefined)
const isSecondModalOpen = ref(false)
const showCreateTemplateModal = ref(false)
const showDiscardNoteModal = ref(false)
const showDiscardTemplateModal = ref(false)
const topics = ref([])

// Tells the tag autocomplete who can see this note, so only eligible users are offered. Computed so that
// privacy and recipient changes take effect while the modal is open.
const userTagContext = computed(() => ({
  noteId: model.value.id,
  isPrivate: model.value.isPrivate,
  recipientCount: noteStore.completeSidSet.size
}))

const selectEscape = event => {
  if (event.key === 'Escape' && !isSecondModalOpen.value && !noteStore.isSaving && !showCreateTemplateModal.value && dialogModel.value) {
    discardRequested()
  }
  return false
}

watch(dialogModel, () => {
  toggleModalBackgroundDisabled(dialogModel.value)
  if (dialogModel.value) {
    getMyNoteTemplates().then(noteStore.setNoteTemplates)
    noteStore.resetModel()
    init().then(note => {
      const onFinish = () => {
        noteStore.setMode(props.initialMode)
        if (isAutoSaveMode(mode.value)) {
          scheduleAutoSaveJob()
        }
        putFocusNextTick(noteStore.mode === 'editTemplate' ? 'create-note-subject' : 'my-templates-button')
        contextStore.setEventHandler('user-session-expired', noteStore.onBoaSessionExpires)
      }
      noteStore.setModel(note)
      if (note.sid) {
        setNoteRecipient(note.sid).then(onFinish)
      } else {
        onFinish()
      }
    })
  } else {
    noteStore.setMode(null)
    noteStore.clearAutoSaveJob()
    disableFocusLock()
    contextStore.removeEventHandler('user-session-expired', noteStore.onBoaSessionExpires)
  }
})

watch(showCreateTemplateModal, isOpen => toggleFocusLock(isOpen))
watch(showDiscardNoteModal, isOpen => toggleFocusLock(isOpen))
watch(showDiscardTemplateModal, isOpen => toggleFocusLock(isOpen))

const addNoteAttachments = attachments => {
  return new Promise(resolve => {
    if (isAutoSaveMode(mode.value)) {
      noteStore.setIsSaving(true)
      addAttachments(model.value.id, attachments).then(response => {
        noteStore.setAttachments(response.attachments)
        noteStore.setIsSaving(false)
        resolve()
      })
    } else {
      const pluralized = pluralize('attachment', attachments.length)
      noteStore.setAttachments(concat(model.value.attachments, attachments))
      alertScreenReader(`${pluralized} added`, false, 'assertive')
      resolve()
    }
  })
}

const afterModalShown = () => {
  const modal = document.getElementById('edit-batch-note-modal')
  modal.removeEventListener('keydown', selectEscape)
  modal.addEventListener('keydown', selectEscape, {capture: true})
  enableFocusLock()
}

const cancelCreateTemplate = () => {
  noteStore.setIsSaving(false)
  showCreateTemplateModal.value = false
  alertScreenReader('Canceled save note as template.')
  putFocusNextTick('btn-save-as-template')
}

const cancelDiscardNote = () => {
  showDiscardNoteModal.value = false
  alertScreenReader('Canceled discard note.')
  putFocusNextTick('create-note-cancel')
}

const cancelDiscardTemplate = () => {
  showDiscardTemplateModal.value = false
  putFocusNextTick('create-note-subject')
}

const createTemplate = title => {
  noteStore.setIsSaving(true)
  alertScreenReader('Creating template')
  const ifAuthenticated = () => {
    // File upload might take time; alert will be overwritten when API call is done.
    showAlert('Creating template...', 60)
    // Save draft before creating template.
    updateAdvisingNote(false).then(() => {
      createNoteTemplate(model.value.id, title).then(() => {
        showCreateTemplateModal.value = false
        showAlert(`Template '${title}' created.`)
        alertScreenReader(`Template '${title}' created.`)
        putFocusNextTick('note-modal-alert-close-btn')
        setTimeout(() => {
          noteStore.setIsSaving(false)
          // Creating a note-template was the user's purpose so we delete any incidental draft note.
          noteStore.setMode(props.initialMode)
          exit(true)
        }, 2000)
      })
    })
  }
  invokeIfAuthenticated(ifAuthenticated, () => {
    noteStore.onBoaSessionExpires()
    showCreateTemplateModal.value = false
    noteStore.setIsSaving(false)
  })
}

const discardNote = () => {
  switch(mode.value) {
  case 'editDraft':
    alertScreenReader('Canceled edit draft note')
    break
  case 'editNote':
    alertScreenReader('Canceled edit note')
    break
  default:
    alertScreenReader('Note discarded.')
    break
  }
  exit(true)
}

const discardRequested = () => {
  if (mode.value === 'editTemplate') {
    const indexOf = noteTemplates.value.findIndex(t => t.id === model.value.id)
    const template = noteTemplates.value[indexOf]
    const noDiff = trim(model.value.subject) === template.subject
      && model.value.body === template.body
      && !size(xor(model.value.topics, template.topics))
      && !size(xorBy(model.value.attachments, template.attachments, 'displayName'))
    if (noDiff) {
      discardTemplate()
    } else {
      showDiscardTemplateModal.value = true
    }
  } else {
    const unsavedChanges = !!trim(model.value.subject)
      || !!stripHtmlAndTrim(model.value.body)
      || size(model.value.topics)
      || size(model.value.attachments)
      || completeSidSet.value.size
    if (unsavedChanges) {
      showDiscardNoteModal.value = true
    } else {
      discardNote()
    }
  }
}

const discardTemplate = () => {
  showDiscardTemplateModal.value = false
  alertScreenReader('Canceled edit template.')
  exit(true)
}

const dismissAlert = () => {
  alert.value = null
  alertScreenReader('Dismissed')
}

const exit = revert => {
  alert.value = dismissAlertSeconds.value = undefined
  showCreateTemplateModal.value = showDiscardNoteModal.value = showDiscardTemplateModal.value = false
  dialogModel.value = false
  return exitSession(revert).then(() => {
    noteStore.setMode(null)
    props.onClose()
  })
}

const init = () => {
  return new Promise(resolve => {
    getTopicsForNotes(false).then(data => {
      topics.value = data
      if (props.noteId) {
        getNote(props.noteId).then(resolve)
      } else {
        createDraftNote(props.sid).then(resolve)
      }
    })
  })
}

const removeAttachmentByIndex = index => {
  const attachment = noteStore.model.attachments[index]
  if (attachment && attachment.id) {
    if (isAutoSaveMode(mode.value)) {
      removeAttachment(model.value, attachment.id).then(() => {
        alertScreenReader(`Removed attachment '${attachment.displayName}'`)
      })
    }
    noteStore.removeAttachmentByIndex(index)
  }
}

const saveAsTemplate = () => {
  return new Promise(resolve => {
    noteStore.setIsSaving(true)
    const ifAuthenticated = () => {
      showCreateTemplateModal.value = true
    }
    invokeIfAuthenticated(ifAuthenticated).finally(resolve)
  })
}

const showAlert = (value, seconds=3) => {
  alert.value = value
  dismissAlertSeconds.value = seconds
}

const toggleFocusLock = isOpen => {
  toggleModalBackgroundDisabled(isOpen)
  isSecondModalOpen.value = isOpen
  if (dialogModel.value) {
    if (isSecondModalOpen.value) {
      disableFocusLock()
    } else {
      enableFocusLock()
    }
  }
}

const updateTemplate = () => {
  noteStore.setIsSaving(true)
  alertScreenReader('Updating template')
  const newAttachments = filter(model.value.attachments, a => !a.id)
  if (newAttachments.length) {
    // File upload might take time; alert will be overwritten when API call is done.
    showAlert('Updating template...', 60)
  }
  updateNoteTemplate(
    model.value.body,
    model.value.deleteAttachmentIds,
    model.value.isPrivate,
    newAttachments,
    model.value.id,
    model.value.subject,
    model.value.topics,
  ).then(template => {
    noteStore.setIsSaving(false)
    alertScreenReader(`Template '${template.title}' updated`)
    exit(false)
  })
}

onBeforeUnmount(() => {
  noteStore.setIsCreateNoteModalOpen(false)
  noteStore.clearAutoSaveJob()
  noteStore.setMode(null)
  contextStore.removeEventHandler('user-session-expired', noteStore.onBoaSessionExpires)
})
</script>

<style>
#note-details .ck-editor__editable {
  height: 11.25rem;
  width: 100%;
}
</style>

<!-- The 'batch' classes (below) are used by Vue transition above. -->
<style scoped>
.batch-enter-active { /* eslint-disable-line vue-scoped-css/no-unused-selector */
  -webkit-transition-duration: 0.3s;
  transition-duration: 0.3s;
  -webkit-transition-timing-function: ease-in;
  transition-timing-function: ease-in;
}
.batch-leave-active { /* eslint-disable-line vue-scoped-css/no-unused-selector */
  -webkit-transition-duration: 0.3s;
  transition-duration: 0.5s;
  -webkit-transition-timing-function: cubic-bezier(0, 1, 0.5, 1);
  transition-timing-function: cubic-bezier(0, 1, 0.5, 1);
}
.batch-enter-to, .batch-leave { /* eslint-disable-line vue-scoped-css/no-unused-selector */
  max-height: 17.5rem;
  overflow: hidden;
}
.batch-enter, .batch-leave-to { /* eslint-disable-line vue-scoped-css/no-unused-selector */
  overflow: hidden;
  max-height: 0;
}
</style>
