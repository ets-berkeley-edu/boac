<template>
  <v-dialog
    v-model="dialog"
    aria-labelledby="peer-advising-note-modal-header"
    class="peer-advising-note-modal"
    :fullscreen="$vuetify.display.width < 750"
    persistent
    scrollable
  >
    <v-card
      class="modal-content pb-2"
      max-width="75rem"
      width="90vw"
    >
      <FocusLock
        :disabled="noteStore.isFocusLockDisabled || isMainFocusLockDisabled"
        data-no-autofocus="true"
        @keydown.esc="closeModal"
      >
        <v-card-title>
          <EditPeerAdvisingNoteHeader
            header-text="New Note"
            :note-templates="noteTemplates"
            :is-note-templates-loading="isNoteTemplatesLoading"
            @template-selected="setTemplate"
          />
        </v-card-title>
        <v-card-text class="peer-advising-note-modal-content pb-6 pt-0 px-6">
          <PeerAdvisingNoteStudentLookup
            :on-clear-selected-student="onClearSelectedStudent"
            :on-select-student="onSelectStudent"
          />
          <div v-if="student" class="font-size-15 mt-2 px-1 text-medium-emphasis">
            <span class="font-weight-bold mr-1">Major{{ studentMajors.length > 1 ? 's' : '' }}:</span>
            <span :class="{'demo-mode-blur': currentUser.inDemoMode}">{{ studentMajorsLabel }}</span>
          </div>
          <v-expand-transition>
            <CompactStudentCourseSchedule v-if="student" class="pb-1 pt-2" :student="student" />
          </v-expand-transition>
          <RichTextEditor
            id="peer-advising-note-body"
            class="pt-4"
            :disabled="isSaving"
            :enable-user-tags="true"
            :initial-value="model.body || ''"
            label="Note Details"
            :on-value-update="noteStore.setBody"
            :show-advising-note-best-practices="true"
            :tagged-users="{}"
            :user-tag-context="userTagContext"
            :invalid-user-tags="invalidUserTags"
            @update:invalid-user-tags="noteStore.setInvalidUserTags"
          />
          <AdvisingNoteTopics
            v-if="topics.length"
            class="pt-5"
            :disabled="isSaving"
            :topics="topics"
          />
          <ContactMethod
            class="mt-4"
            :disabled="isSaving"
            :is-peer-advising="true"
          />
          <AdvisingNoteAttachments
            :add="addNoteAttachments"
            :attachments="noteStore.model.attachments"
            class="pt-5"
            :disabled="!!(noteStore.isSaving || noteStore.boaSessionExpired)"
            :note="noteStore.model"
            :remove="removeAttachmentByIndex"
          />
        </v-card-text>
        <v-card-actions class="justify-end">
          <CreateNoteFooter
            class="pt-3"
            :discard="discardRequested"
            discard-button-label="Cancel"
            :exit="closeModal"
            publish-button-label="Save"
          />
          <AreYouSureModal
            v-if="isAreYouSureModalOpen"
            v-model="isAreYouSureModalOpen"
            :function-cancel="onCancelDiscard"
            :function-confirm="() => closeModal('Confirmed')"
            modal-header="Discard unsaved note?"
            text="Are you sure you want to discard unsaved changes?"
          />
        </v-card-actions>
      </FocusLock>
    </v-card>
  </v-dialog>
</template>

<script setup lang="ts">
import {computed, onMounted, ref, watch} from 'vue'
import {concat, get, size} from 'lodash'
import {storeToRefs} from 'pinia'
import FocusLock from 'vue-focus-lock'
import type {BasicStudent, BasicStudentLabeled, NoteAttachment, NoteRecipients, NoteTemplate, NoteTopic, TagContext} from '@/lib/types'
import AdvisingNoteAttachments from '@/components/note/AdvisingNoteAttachments.vue'
import AdvisingNoteTopics from '@/components/note/AdvisingNoteTopics.vue'
import AreYouSureModal from '@/components/util/AreYouSureModal.vue'
import CompactStudentCourseSchedule from '@/components/peer/note/CompactStudentCourseSchedule.vue'
import ContactMethod from '@/components/note/ContactMethod.vue'
import CreateNoteFooter from '@/components/note/CreateNoteFooter.vue'
import EditPeerAdvisingNoteHeader from '@/components/peer/note/EditPeerAdvisingNoteHeader.vue'
import PeerAdvisingNoteStudentLookup from '@/components/peer/note/PeerAdvisingNoteStudentLookup.vue'
import RichTextEditor from '@/components/util/RichTextEditor.vue'
import {alertScreenReader, pluralize, putFocusNextTick, stripHtmlAndTrim, toggleModalBackgroundDisabled} from '@/lib/utils'
import {clearNoteRecipients, setNoteRecipient} from '@/stores/note-edit-session/note-edit-session-utils'
import {getBasicStudent} from '@/api/peer-advising-users'
import {getPeerAdvisingTopics} from '@/api/peer-advising-notes'
import {getNoteTemplatesForPeerAdvising} from '@/api/note-templates'
import {removeAttachment} from '@/api/notes'
import {useContextStore} from '@/stores/context'
import {useNoteStore} from '@/stores/note-edit-session'

const dialog = defineModel<boolean>({
  required: true,
  type: Boolean
})

const props = defineProps({
  peerAdvisingDepartmentId: {
    required: true,
    type: Number
  }
})

const isAreYouSureModalOpen = ref(false)
const isMainFocusLockDisabled = ref(false)
const currentUser = useContextStore().currentUser
const noteStore = useNoteStore()
const noteTemplates = ref<NoteTemplate[]>([])
const isNoteTemplatesLoading = ref(false)
const recipients = computed<NoteRecipients>(() => noteStore.recipients)
const student = ref<BasicStudent | undefined>()
const studentMajors = computed(() => student.value?.majors || [])
const studentMajorsLabel = computed(() => studentMajors.value.length ? studentMajors.value.join(', ') : 'No major declared')
const studentName = computed(() => `${get(student.value, 'firstName')} ${get(student.value, 'lastName')}`)
const topics = ref<NoteTopic[]>([])
// invalidUserTags lives in the store, which CreateNoteFooter also reads, so Save is blocked while a tag would be rejected.
const {invalidUserTags, isSaving, model} = storeToRefs(noteStore)

// Peer advising notes are scoped to the author's peer advising department when offering users to tag.
const userTagContext = computed<TagContext>(() => ({peerAdvisingDepartmentId: props.peerAdvisingDepartmentId}))

onMounted(() => {
  getPeerAdvisingTopics().then(data => {
    topics.value = data
  })
  isNoteTemplatesLoading.value = true
  getNoteTemplatesForPeerAdvising(props.peerAdvisingDepartmentId).then(data => {
    noteTemplates.value = data
    isNoteTemplatesLoading.value = false
  })
})

watch(dialog, isOpen => {
  toggleModalBackgroundDisabled(isOpen)
  putFocusNextTick(isOpen ? 'peer-advising-note-templates-button' : 'peer-advisor-create-note-button')
})

watch(isAreYouSureModalOpen, isOpen => {
  isMainFocusLockDisabled.value = isOpen
})

const addNoteAttachments = (attachments: NoteAttachment[]) => {
  return new Promise<void>(resolve => {
    const pluralized = pluralize('attachment', attachments.length)
    noteStore.setAttachments(concat(model.value.attachments, attachments))
    alertScreenReader(`Added ${pluralized}`, false, 'assertive')
    resolve()
  })
}

const onCancelDiscard = () => {
  isAreYouSureModalOpen.value = false
  putFocusNextTick('create-note-cancel')
}

const closeModal = (srText?: string) => {
  isAreYouSureModalOpen.value = false
  if (srText) {
    alertScreenReader(srText)
  }
  dialog.value = false
  isAreYouSureModalOpen.value = false
  student.value = undefined
  noteStore.setIsCreateNoteModalOpen(false)
  noteStore.exitSession()
}

const discardRequested = () => {
  const body = stripHtmlAndTrim(model.value.body)
  const unsavedChanges = !model.value.id && !!(body || size(model.value.topics) || size(recipients.value.sids))
  if (unsavedChanges) {
    isAreYouSureModalOpen.value = true
    putFocusNextTick('are-you-sure-confirm')
  } else {
    closeModal('Canceled')
  }
}

const onClearSelectedStudent = () => {
  if (student.value) {
    alertScreenReader(`Removed ${studentName.value}`)
    student.value = undefined
  }
  clearNoteRecipients()
}

const onSelectStudent = (selectedStudent: BasicStudentLabeled | undefined) => {
  const sid = get(selectedStudent, 'sid')
  if (sid) {
    getBasicStudent(sid).then(data => {
      student.value = data
      setNoteRecipient(sid)
      alertScreenReader(`${studentName.value} selected. Course schedule displayed below.`)
      putFocusNextTick('find-student-autocomplete-clear-btn')
    })
  } else {
    onClearSelectedStudent()
  }
}

const removeAttachmentByIndex = (index: number) => {
  const attachment = noteStore.model.attachments[index]
  if (attachment) {
    if (attachment.id) {
      removeAttachment(model.value, attachment.id).then(() => {
        alertScreenReader(`Removed attachment '${attachment.displayName}'`)
      })
    }
    noteStore.removeAttachmentByIndex(index)
  }
}

const setTemplate = (template: NoteTemplate) => {
  model.value.body = template.body
  model.value.topics = template.topics
  model.value.noteTemplateId = template.id
}
</script>

<style>
#peer-advising-note-body .ck-editor__editable_inline {
  min-height: 6.25rem;
}
.peer-advising-note-modal {
  --v-overlay-opacity: 0.9;
}
.peer-advising-note-modal-content {
  height: calc(100vh - 225px);
  max-height: fit-content;
  overflow-y: auto;
}
.v-dialog--fullscreen .peer-advising-note-modal-content {
  height: calc(100vh - 150px);
}
</style>
