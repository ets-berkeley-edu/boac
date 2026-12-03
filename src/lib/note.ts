import {each, filter, findIndex, flatMap, get, includes, isEmpty, map, size, trim} from 'lodash'
import type {
  AcademicTimelineMessage,
  Attachment,
  BoaConfig,
  BoaUser,
  DepartmentMembership,
  DepartmentMembershipRole,
  EForm,
  Note,
  NoteComment,
  NoteTemplate,
  TaggedUsers,
} from '@/lib/types'
import {getPeerAdvisorDepartmentMemberships} from '@/lib/berkeley-department'
import {isPeerAdvisor, isPeerAdvisorManager} from '@/lib/boa-user'
import {renderUserTags} from '@/lib/user-tags'
import {oxfordJoin, stripHtmlAndTrim} from '@/lib/utils'
import {useContextStore} from '@/stores/context'
import {useNoteStore} from '@/stores/note-edit-session'

export function addFileDropEventListeners(): void {
  const preventFileDropOutsideFormControl = e => {
    const classList = get(e.target, 'classList', '')
    if (!classList.contains('choose-file-for-note-attachment')) {
      e.preventDefault()
      e.dataTransfer.effectAllowed = 'none'
      e.dataTransfer.dropEffect = 'none'
    }
  }
  window.addEventListener('dragenter', preventFileDropOutsideFormControl, false)
  window.addEventListener('dragover', preventFileDropOutsideFormControl)
  window.addEventListener('drop', preventFileDropOutsideFormControl)
}

export function canUserEditNote(note: Note, user: BoaUser): boolean {
  const isAuthor: boolean = user.uid === get(note.author, 'uid')
  const canSeeBody: boolean = !note.isPrivate || user.canAccessPrivateNotes
  let canEdit: boolean = false
  if (user.canAccessAdvisingData && isAuthor) {
    canEdit = canSeeBody
  } else if (note.peerAdvisingDepartmentId) {
    const isMemberWithRole = (role: DepartmentMembershipRole): boolean => {
      const memberships: DepartmentMembership[] = getPeerAdvisorDepartmentMemberships(user, role)
      return map(memberships, 'peerAdvisingDepartmentId').includes(note.peerAdvisingDepartmentId)
    }
    if (isPeerAdvisorManager(user) && isMemberWithRole('peer_advisor_manager')) {
      // A PAM can edit their own notes and those of the department's peer advisors, but not another PAM's.
      canEdit = isAuthor || !!get(note.author, 'isPeerAdvisorInDepartment')
    } else if (isAuthor && isPeerAdvisor(user)) {
      canEdit = isMemberWithRole('peer_advisor')
    }
  }
  return canEdit
}

export function shouldDisplayUpdatedAt(message: AcademicTimelineMessage) {
  return message.updatedAt && (message.updatedAt !== message.createdAt) && (message.type !== 'appointment')
}

// The first line of an HTML body as plain text. Pass the body's taggedUsers to show tags as "@Name": they are swapped in
// before the HTML is stripped, so a name stays escaped wherever the summary is rendered with v-html.
export function stripHtmlAndSummarize(html: string, taggedUsers?: TaggedUsers | null) {
  const message: string = renderUserTags(html, taggedUsers)
  const cleanse = (s: string) => {
    const spaced = s
      .replace(/<br\s*\/?>/gi, ' ')
      .replace(/<\/(p|div|li)>/gi, ' ')
      .replace(/\r\n|\n|\r/g, ' ')
    return stripHtmlAndTrim(spaced).replace(/\s+/g, ' ')
  }
  let summary: string | undefined = undefined
  const cleansed: string = cleanse(message)
  if (cleansed) {
    const regex: string = ['<br\\s*/?>', '</p>', '</div>', '</li>'].map(phrase => `(${phrase})`).join('|')
    const index: number = message.search(new RegExp(regex, 'i'))
    summary = cleanse(index === -1 ? message : message.slice(0, index))
  }
  return summary || cleansed
}

export function summarizeNoteForAcademicTimeline(message: AcademicTimelineMessage, isCollapsedView?: boolean): string {
  // Appointments, alerts and other timeline items carry their text in 'message'. Notes carry it in 'body'.
  let summary = message.message
  if ('note' === message.type) {
    if (message.subject) {
      summary = message.subject
    } else if (message.body && size(message.body)) {
      if (isCollapsedView) {
        // Notes without a subject get a pseudo-subject line using the first line of the note body.
        summary = stripHtmlAndSummarize(message.body, message.taggedUsers)
      } else {
        summary = renderUserTags(message.body, message.taggedUsers)
      }
    } else if (message.category) {
      summary = `${message.category}${message.subcategory ? `, ${message.subcategory}` : ''}`
    } else if (message.peerAdvisingDepartmentId && size(message.topics)) {
      summary = isCollapsedView ? summarizeTopics(message.topics) : ''
    } else {
      summary = `${!isEmpty(message.author.departments) ? message.author.departments[0].deptName : ''} advisor ${message.author.name || ''}`
      if (message.topics && size(message.topics)) {
        summary += `: ${oxfordJoin(message.topics)}`
      }
    }
  } else if ('eForm' === message.type) {
    const eForm: EForm = message.eForm
    if (eForm.dataSource === 'student_cpp_change_eforms') {
      summary = `Career Program Plan eForm: ${eForm.action} – ${eForm.status}`
    } else if (eForm.dataSource === 'student_course_load_eforms') {
      summary = `Reduced Course Load eForm: ${eForm.action} – ${eForm.status}`
    } else if (eForm.dataSource === 'student_late_drop_eforms') {
      summary = `Late Change of Schedule Request eForm: ${eForm.action} – ${eForm.status}`
    } else {
      summary = `eForm: ${eForm.action} – ${eForm.status}`
    }
  } else if ('appointment' === message.type) {
    if (message.createdBy === 'Calendly') {
      summary = `${trim(message.appointmentTitle)}, with ${message.advisor.name}`
    } else if (message.appointmentTitle && message.appointmentTitle.trim().length) {
      summary = message.appointmentTitle
    } else if (message.details && message.details.trim().length) {
      summary = isCollapsedView ? stripHtmlAndTrim(message.details).replace(/\n\r/g, ' ') : message.details
    } else {
      summary = message.legacySource === 'SIS' ? 'Imported SIS Appt' : 'Advising Appt'
      if (get(message, 'advisor.name')) {
        summary = `${summary}: ${message.advisor.name}`
      }
    }
  }
  return summary
}

export function summarizeTopics(topics: string[]): string {
  return `Topic${topics.length === 1 ? '' : 's'}: ${oxfordJoin(topics)}`
}

export function mergePeerAdvisingNoteUpdate(existingNote: Note, updatedNote: Note): Note {
  return {
    ...updatedNote,
    peerAdvisingDepartment: updatedNote.peerAdvisingDepartment ?? existingNote.peerAdvisingDepartment,
    student: updatedNote.student ?? existingNote.student,
  }
}

export function timelineAnchor(note: Note|NoteComment) {
  if ('parentNoteId' in note && note.parentNoteId) {
    return `timeline-note-${note.parentNoteId}_comment-${note.id}`
  }
  return `timeline-note-${note.id}`
}

export function updateNoteComments(parentNote: Note, comment: NoteComment) {
  if (!parentNote.comments) {
    parentNote.comments = []
  }
  const existingCommentIndex = findIndex(parentNote.comments, {'id': comment.id})
  if (existingCommentIndex >= 0) {
    parentNote.comments.splice(existingCommentIndex, 1, comment)
  } else {
    parentNote.comments.push(comment)
  }
}

export function getFileExtension(filename: string): string {
  const name: string = trim(filename)
  const index: number = name.lastIndexOf('.')
  return index >= 0 ? name.substring(index + 1).toLowerCase() : ''
}

export function isAllowedAttachmentType(filename: string): boolean {
  const allowedExtensions: string[] = flatMap(useContextStore().config.allowedAttachmentTypes, 'extensions')
  return includes(allowedExtensions, getFileExtension(filename))
}

export function validateAttachment(attachments: Attachment[], existingAttachments: Attachment[]): string | null {
  const maxAttachmentMegabytes: number = 20
  const maxAttachmentBytes: number = maxAttachmentMegabytes * 1024 * 1024
  if (!(attachments && attachments.length)) {
    return 'No attachment provided.'
  }
  const config: BoaConfig = useContextStore().config
  if (size(attachments) + size(existingAttachments) > config.maxAttachmentsPerNote) {
    return `A note can have no more than ${config.maxAttachmentsPerNote} attachments.`
  }
  let error: string | null = null
  for (const attachment of attachments) {
    if (attachment.size > maxAttachmentBytes) {
      error = `The file '${attachment.name}' is too large. Attachments are limited to ${maxAttachmentMegabytes} MB in size.`
      break
    }
    const matching = filter(existingAttachments, a => attachment.name === a.displayName)
    if (matching.length) {
      error = `Another attachment has the name '${attachment.name}'. Please rename your file.`
      break
    }
  }
  return error
}

export function validateTemplateTitle(template: NoteTemplate) {
  const title = template.title
  let msg: string | undefined = undefined
  if (isEmpty(title)) {
    msg = 'Name is required'
  } else if (size(title) > 255) {
    msg = 'Name must be 255 characters or fewer'
  } else {
    const myTemplates = useNoteStore().noteTemplates
    each(myTemplates, existing => {
      if (
        (!template.id || template.id !== existing.id) &&
        title.toUpperCase() === trim(existing.title.toUpperCase())
      ) {
        msg = `You have an existing template named '${title}'. Please choose a different name.`
        return false
      }
    })
  }
  return msg
}
