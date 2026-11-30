import type {StoreDefinition} from 'pinia'
import {cloneDeep, find, isNil, noop, sortBy} from 'lodash'
import {defineStore} from 'pinia'
import type {Attachment, InvalidUserTag, NoteEditSessionModel, NoteRecipients, NoteTemplate} from '@/lib/types'
import {getDefaultModel, onVisibilityChange} from '@/stores/note-edit-session/note-edit-session-utils'

const VALID_MODES = [
  'createBatch',
  'createNote',
  'createPeerAdvisorNote',
  'editDraft',
  'editNote',
  'editPeerAdvisorNote',
  'editTemplate',
]

function $_getDefaultRecipients(): NoteRecipients {
  return {
    cohorts: [],
    curatedGroups: [],
    sids: []
  }
}

export const useNoteStore: StoreDefinition = defineStore('note', {
  state: () => ({
    autoSaveJob: undefined as number | null | undefined,
    boaSessionExpired: false,
    completeSidSet: new Set<string>(),
    // Tags in the note body the backend would reject. RichTextEditor keeps it current; the footer and inline editor block
    // Publish while it isn't empty.
    invalidUserTags: new Array<InvalidUserTag>(),
    isAutoSavingDraftNote: false,
    isCreateNoteModalOpen: false,
    isFocusLockDisabled: false,
    isSaving: false,
    isSecondModalOpen: false,
    isUploadingAttachments: false,
    noteTemplateId: undefined as number | undefined,
    isRecalculating: false,
    mode: undefined as string | undefined,
    model: getDefaultModel(),
    noteTemplates: new Array<NoteTemplate>(),
    originalModel: getDefaultModel(),
    recipients: $_getDefaultRecipients(),
    template: undefined
  }),
  getters: {
    disableNewNoteButton: state => !!state.mode
  },
  actions: {
    addTopic(topic: string) {
      this.model.topics.push(topic)
    },
    clearAutoSaveJob() {
      if (this.autoSaveJob !== null) {
        clearTimeout(this.autoSaveJob)
        this.autoSaveJob = null
      }
    },
    exitSession() {
      document.onvisibilitychange = noop
      if (this.autoSaveJob !== null) {
        clearTimeout(this.autoSaveJob)
        this.autoSaveJob = null
      }
      this.completeSidSet = new Set()
      this.invalidUserTags = []
      this.isCreateNoteModalOpen = false
      this.isSaving = false
      this.isSecondModalOpen = false
      this.isUploadingAttachments = false
      this.mode = undefined
      this.model = getDefaultModel()
      this.originalModel = cloneDeep(this.model)
      this.recipients = $_getDefaultRecipients()
    },
    onBoaSessionExpires() {
      this.boaSessionExpired = true
    },
    onUpdateTemplate(template: NoteTemplate) {
      const indexOf = this.noteTemplates.findIndex(t => t.id === template.id)
      Object.assign(this.noteTemplates[indexOf], template)
    },
    removeAllStudents() {
      this.recipients.sids = []
    },
    removeAttachmentByIndex(index: number) {
      const attachment = this.model.attachments[index]
      if (attachment.id) {
        this.model.deleteAttachmentIds.push(attachment.id)
      }
      this.model.attachments.splice(index, 1)
    },
    removeTopic(topic: string) {
      this.model.topics.splice(this.model.topics.indexOf(topic), 1)
    },
    resetModel() {
      this.invalidUserTags = []
      this.model = getDefaultModel()
    },
    setAttachments(attachments: Attachment[]) {
      this.model.attachments = sortBy(attachments, ['name', 'id'])
    },
    setAutoSaveJob(jobId: number | null) {
      if (this.autoSaveJob !== null) {
        clearTimeout(this.autoSaveJob)
      }
      this.autoSaveJob = jobId
      if (jobId) {
        document.onvisibilitychange = onVisibilityChange
      }
    },
    setBody(body: string) {
      this.model.body = body
    },
    setCompleteSidSet(completeSidSet: string[]) {
      this.completeSidSet = new Set(completeSidSet)
    },
    setContactType(contactType: string) {
      this.model.contactType = contactType
    },
    setFocusLockDisabled(isDisabled: boolean) {
      this.isFocusLockDisabled = isDisabled
    },
    setIsAutoSavingDraftNote(value: boolean) {
      this.isAutoSavingDraftNote = value
    },
    setIsCreateNoteModalOpen(value: boolean) {
      this.isCreateNoteModalOpen = value
    },
    setInvalidUserTags(invalidUserTags: InvalidUserTag[]) {
      this.invalidUserTags = invalidUserTags
    },
    setIsDraft(isDraft: boolean) {
      this.model.isDraft = isDraft
    },
    setIsPrivate(isPrivate: boolean) {
      this.model.isPrivate = isPrivate
    },
    setIsRecalculating(isRecalculating: boolean) {
      this.isRecalculating = isRecalculating
    },
    setIsSaving(isSaving: boolean) {
      this.isSaving = isSaving
    },
    setIsSecondModalOpen(value: boolean) {
      this.isSecondModalOpen = value
    },
    setIsUploadingAttachments(value: boolean) {
      this.isUploadingAttachments = value
    },
    setMode(mode: string) {
      if (isNil(mode)) {
        this.mode = undefined
      } else if (find(VALID_MODES, type => mode.match(type))) {
        this.mode = mode
      } else {
        throw new TypeError('Invalid mode: ' + mode)
      }
    },
    setModelId(modelId: number) {
      this.model.id = modelId
    },
    setNoteTemplateId(noteTemplateId: number) {
      this.noteTemplateId = noteTemplateId
    },
    setModel(note?: NoteEditSessionModel) {
      if (note) {
        const model = cloneDeep(note)
        this.model = {
          attachments: model.attachments || [],
          author: model.author || {},
          body: model.body,
          comments: model.comments,
          contactType: model.contactType || undefined,
          deleteAttachmentIds: [],
          id: model.id,
          isDraft: model.isDraft,
          isPrivate: model.isPrivate,
          noteTemplateId: model.noteTemplateId,
          peerAdvisingDepartmentId: model.peerAdvisingDepartmentId,
          peerAdvisingStudentRecipient: model.peerAdvisingStudentRecipient,
          setDate: model.setDate,
          sid: model.sid,
          subject: model.subject,
          taggedUsers: model.taggedUsers || {},
          topics: model.topics || []

        }
      } else {
        this.model = getDefaultModel()
      }
      this.originalModel = cloneDeep(this.model)
    },
    setNoteTemplates(templates: NoteTemplate[]) {
      this.noteTemplates = templates
    },
    setRecipients(recipients: NoteRecipients) {
      this.recipients = recipients
    },
    setSetDate(setDate: string) {
      this.model.setDate = setDate
    },
    setSubject(subject: string) {
      this.model.subject = subject
    }
  }
})
