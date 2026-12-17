import type {Cohort} from '@/lib/types-cohorts'

export type AcademicTimelineMessage = {
  advisor: BoaUserBasic,
  appointmentTitle?: string,
  author: NoteAuthor,
  body?: string,
  category?: string,
  createdAt?: string,
  createdBy?: string,
  details?: string,
  eForm: EForm,
  legacySource: string,
  message?: string,
  peerAdvisingDepartmentId?: number,
  subcategory?: string,
  subject: string,
  taggedUsers?: TaggedUsers,
  topics: string[],
  type: string,
  updatedAt?: string
}

export type Attachment = {
  displayName: string,
  id: number,
  name: string,
  size: number
}

export interface BasicStudent extends HasName {
  majors?: string[],
  sid: string,
  uid: string
}

export interface BasicStudentLabeled extends BasicStudent {label: string}

export type AllowedAttachmentType = {
  extensions: string[],
  label: string
}

export type BoaConfig = {
  academicStandingDescriptions: object,
  allowedAttachmentTypes: AllowedAttachmentType[],
  apiBaseUrl: string,
  csrfToken: string,
  currentEnrollmentTerm: string,
  currentEnrollmentTermId: number,
  defaultTermUnitsAllowed: {
    max: number,
    min: number
  },
  degreeCheckBatchStudentLimit: number,
  devAuthEnabled: boolean,
  draftNoteSubjectPlaceholder: string,
  fixedWarningOnAllPages: boolean,
  gaMeasurementId: string,
  isProduction: boolean,
  isVueAppDebugMode: boolean,
  maxAttachmentsPerNote: number,
  noteContactTypes: NoteContactType[],
  notesDraftAutoSaveInterval: number,
  pingFrequency: number,
  supportEmailAddress: string,
  timezone: string
}

export interface BoaUserBasic {
  id: number,
  name: string | undefined,
  uid: string
}

export interface BoaUser extends BoaUserBasic, CalNetUser {
  automateDegreeProgressPermission: boolean,
  calNetDepartments: HasDeptCode[],
  canAccessAdmittedStudents: boolean,
  canAccessAdvisingData: boolean,
  canAccessCanvasData: boolean,
  canAccessPrivateNotes: boolean,
  canEditDegreeProgress: boolean,
  canReadDegreeProgress: boolean,
  createdAt: string,
  degreeProgressPermission: string | undefined,
  deletedAt: string | undefined,
  departments: BoaUserDepartment[],
  disabledAt: string | undefined,
  inDemoMode: boolean,
  isAdmin: boolean,
  isAuthenticated: boolean,
  isBlocked: boolean,
  isDemoModeAvailable: boolean,
  myCohorts: Cohort[],
  myCuratedGroups: CuratedGroup[],
  myDraftNoteCount: number | undefined,
  myUnreadMessageCount: number | undefined,
  preferences: {
    sortBy: string | undefined,
    termId: string | undefined
  },
  title: string | undefined
}

export interface BoaUserDepartment extends HasDeptCode {
  id: number,
  memberships: DepartmentMembership[]
}

export type BoaUsersFilter = {
  deptCode: string | undefined,
  peerAdvisingDepartmentId: number | undefined,
  role: string,
  searchPhrase: string,
  status: string,
  type: string
}

export type CalNetUser = {
  campusEmail: string,
  csid: string,
  email: string,
  firstName: string,
  isExpiredPerLdap: string,
  lastName: string,
  name: string | undefined,
  title: string | undefined,
  uid: string
}

export type CuratedGroup = {
  domain: string,
  id: number,
  name: string,
  ownerName?: string,
  ownerUid?: string,
  totalStudentCount: number
}

export type Course = {
  sections: Section[],
  waitlisted: boolean
}

export type CourseRequirement = {
  categoryType: ('Course Requirement' | 'Campus Requirement'),
  courses: DegreeProgressCourse[],
  id: number
}

export type Category = {
  categoryType: 'Category',
  courseRequirements: CourseRequirement[],
  courses: DegreeProgressCourse[],
  id: number,
  name: string,
  parentCategoryId?: number,
  subcategories: Category[],
  uxPositionX: number,
  uxPositionY: number
}

export type DegreeProgressCourse = {
  id: number,
  manuallyCreatedAt: string,
  manuallyCreatedBy: number,
  sectionId: number,
  sis: {
    units: number
  },
  termId: number,
  units: number
}

export type DegreeProgressCourses = {
  assigned: DegreeProgressCourse[],
  unassigned: DegreeProgressCourse[]
}

export type DegreeTemplate = {
  id: number,
  archivedAt: string | undefined,
  categories: Category[] | undefined,
  courses: DegreeProgressCourse[] | undefined,
  createdAt: string | undefined,
  createdBy: string | undefined,
  deletedAt: string | undefined,
  name: string | undefined,
  note: string | undefined,
  parentTemplateId: string | undefined,
  parentTemplateUpdatedAt: string | undefined,
  sid: string | undefined,
  unitRequirements: object[] | undefined,
  updatedAt: string | undefined,
  updatedBy: string | undefined
}

export interface Department extends HasDeptCode {
  id: number,
  memberCount: number,
  peerAdvisingDepartments: PeerAdvisingDepartment[]
}

export type DepartmentMembership = {
  deletedAt: string | undefined,
  role: DepartmentMembershipRole,
  automateMembership?: boolean,
  peerAdvisingDepartmentId?: number,
  peerAdvisingDepartmentName?: string
}

export type DepartmentMembershipRole = 'advisor' | 'director' | 'peer_advisor' | 'peer_advisor_manager'

export type DraggingContext = {
  course: DegreeProgressCourse | undefined,
  dragContext: unknown | undefined,
  target: unknown | undefined
}

export type EForm = {
  action: string,
  dataSource: string,
  status: string
}

export type ElWithObserver = HTMLElement & {
  __observer?: MutationObserver
}

export type Enrollment = {
  displayName: string,
  sections: Section[],
  title: string,
  units: number
}

export type ExportListOption = {
  text: string,
  value: string,
  disabled?: boolean
}

export interface HasDeptCode {
  deptCode: string,
  deptName: string
}

export interface HasName {
  firstName: string,
  lastName: string
}

// Shape of one entry in the 'invalid' list returned by the user-tag validation endpoint (BE-5 contract).
export type InvalidUserTag = {
  uid: string,
  name: string | null,
  reason: string
}

export type Note = {
  id: number,
  attachments: NoteAttachment[],
  author: NoteAuthor,
  body: string,
  comments: NoteComment[],
  contactType: string,
  createdAt: string,
  deletedAt: string,
  isDraft: string,
  isPrivate: string,
  peerAdvisingDepartmentId: number,
  peerAdvisingDepartment?: PeerAdvisingDepartment,
  setDate: string,
  sid: string,
  student: BasicStudent,
  subject: string,
  taggedUsers?: TaggedUsers,
  topics: string[],
  updatedAt: string
}

export type NoteAttachment = {
  id: number,
  displayName: string,
  filename: string,
  uploadedBy: string,
}

export type NoteAuthor = {
  id: number,
  departments: HasDeptCode[],
  email: string,
  isPeerAdvisorInDepartment?: boolean,
  name: string,
  role: string,
  sid: string,
  uid: string
}

export type NoteComment = {
  id: number,
  attachments: NoteAttachment[],
  author: NoteAuthor,
  body: string,
  createdAt?: string,
  deletedAt?: string,
  parentNoteId: number,
  taggedUsers?: TaggedUsers,
  updatedAt?: string
}

export type NoteContactType = {
  isAvailableToPeerAdvisors: boolean,
  value: string
}

export type NoteEditSessionModel = {
  attachments: Attachment[],
  author: object,
  body: string | undefined,
  comments: NoteComment[],
  contactType: string | undefined,
  deleteAttachmentIds: number[],
  id: number,
  isDraft: boolean,
  isPrivate: boolean,
  peerAdvisingDepartmentId: number | undefined,
  setDate: string | undefined,
  sid: string | undefined,
  subject: string | undefined,
  taggedUsers?: TaggedUsers,
  topics: string[]
  noteTemplateId: number | undefined,
  peerAdvisingStudentRecipient: string | null
}

export type NoteRecipients = {
  cohorts?: Cohort[],
  curatedGroups?: CuratedGroup[],
  sids: string[]
}

export type NoteTemplate = {
  id: number,
  body: string,
  title: string,
  topics: string[]
}

export type NoteTopic = {
  topic: string
}

export type Pagination = {
  currentPage: number,
  itemsPerPage: number
}

export type PeerAdvisingDepartment = {
  id: number,
  name: string,
  deptCode: string,
  deptName: string,
  peerAdvisingDepartmentMembers: BoaUser[],
  universityDeptName: string
}

export type ScreenReaderAlert = {
  message: string,
  politeness: string
}

export type Section = {
  enrollmentStatus: string,
  gradingBasis: string,
  incompleteComments: string,
  incompleteLapseGradeDate: string,
  incompleteStatusCode: string,
  sectionId: number,
  sectionNumber: number
}

export type SelectOption<T> = {
  disabled?: boolean,
  text: string,
  value: T
}

export type ServiceAnnouncement = {
  isPublished: boolean,
  text: string
}

export interface Student extends HasName {
  sid: string,
  uid: string,
  academicCareerStatus: string,
  academicStanding: string,
  alertCount?: number,
  degrees?: object[],
  enrollmentTerms: object
}

// Describes where the author is typing, so the backend can scope who may be tagged (BE-5 contract).
export type TagContext = {
  noteId?: number,
  parentNoteId?: number,
  peerAdvisingDepartmentId?: number,
  commentParentType?: string,
  commentParentId?: number,
  isPrivate?: boolean,
  recipientCount?: number
}

// One user offered in the @ autocomplete list (BE-5 contract).
export type TaggableUser = {
  uid: string,
  name: string,
  title: string | null,
  deptName: string | null
}

// Tagged users on a saved note or comment, keyed by UID; null marks a user whose name can no longer be shown (BE-5 contract).
export type TaggedUsers = {
  [uid: string]: {name: string} | null
}

export type TermEnrollment = {
  termId: number,
  termName: string,
  enrollments: Enrollment[]
}

// The /messages filters. A filter that is left out matches every message.
export type UserTagFilters = {
  messageTypes?: string[],
  readState?: 'read' | 'unread'
}
