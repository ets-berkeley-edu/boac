<template>
  <v-container class="pa-6" fluid>
    <v-row class="mr-0">
      <v-col
        cols="12"
        lg="3"
        md="4"
        sm="5"
      >
        <section aria-labelledby="page-header">
          <h1 id="page-header">Messages</h1>
          <div class="d-flex align-center border-b-md flex-wrap pb-1">
            <MessageFilters v-model="filtersApplied" :is-archive="showingArchive" />
            <span :aria-hidden="true" class="text-disabled mx-1">|</span>
            <v-btn
              id="toggle-archive-btn"
              class="opacity-100"
              color="primary"
              density="compact"
              slim
              variant="plain"
              @click="onToggleArchive"
            >
              {{ `${showingArchive ? 'Hide' : 'Show'} Archive` }}
            </v-btn>
            <span :aria-hidden="true" class="text-disabled mx-1">|</span>
            <span
              v-if="!showingArchive && !isLoading"
              id="notifications-unread-count"
              class="notifications-count"
              :class="{'font-weight-bold': newMessageCount}"
            >
              {{ newMessageCount }} New
            </span>
            <span
              v-if="showingArchive && !isLoading"
              id="notifications-archived-count"
              class="notifications-count"
            >
              {{ pluralize('Msg', archivePage.total) }}.
            </span>
          </div>
          <v-progress-linear
            v-if="isLoading"
            color="primary"
            height="2"
            indeterminate
            size="x-small"
          />
          <p
            v-if="!isLoading && size(notifications) && !size(filteredNotifications)"
            id="no-messages-match-filters"
            class="pl-2 py-2 text-medium-emphasis"
          >
            <span v-if="!showingArchive">No messages match the selected filters</span>
            <span v-if="showingArchive">No archived messages</span>
          </p>
          <ul v-if="!isLoading && size(filteredNotifications)">
            <li
              v-for="notification in filteredNotifications"
              :key="messageKey(notification)"
              class="border-b-sm list-no-bullets"
              :class="{
                'bg-pale-blue': isSelected(notification)
              }"
            >
              <div class="d-flex align-start justify-space-between py-2">
                <button
                  :id="`${messageKey(notification)}-select-btn`"
                  :aria-current="isSelected(notification) ? 'true' : undefined"
                  class="d-block message-select-btn px-1 px-lg-2"
                  :class="{
                    'opacity-40': notification.readByUser,
                    'opacity-70': notification.readByUser && isSelected(notification)
                  }"
                  type="button"
                  @click="() => showDetail(notification)"
                >
                  <div class="d-flex align-baseline justify-space-between" :class="{'font-weight-bold': !notification.readByUser}">
                    <div
                      :id="`${messageKey(notification)}-author`"
                      class="mr-1 text-truncate"
                    >
                      {{ authorName(notification) }}
                    </div>
                    <div :id="`${messageKey(notification)}-date`">{{ dateOrTime(messageDate(notification.object)) }}</div>
                  </div>
                  <div class="d-flex align-center justify-space-between">
                    <AcademicTimelineCategory
                      class="mr-2"
                      id-prefix="notifications"
                      :label="messageLabel(notification.object)"
                      :message="notification.object"
                    />
                    <span
                      v-if="get(notification.object, 'student')"
                      :id="`${messageKey(notification)}-student`"
                      class="d-block text-medium-emphasis text-truncate"
                    >
                      {{ notification.object.student.name }} ({{ notification.object.student.sid }})
                    </span>
                  </div>
                  <div :id="`${messageKey(notification)}-subject`" class="d-block font-weight-bold">
                    {{ messageTitle(notification.object) }}
                  </div>
                  <div :id="`${messageKey(notification)}-body`" class="w-100">
                    <div
                      class="line-clamp-2"
                      v-html="stripHtmlAndSummarize(messageText(notification.object), get(notification.object, 'taggedUsers'))"
                    />
                  </div>
                </button>
                <div class="px-2 context-menu-btn">
                  <v-menu eager>
                    <template #activator="{ props }">
                      <v-btn
                        :id="`${messageKey(notification)}-context-menu-btn`"
                        height="1.5rem"
                        width="1.5rem"
                        :icon="mdiDotsHorizontalCircleOutline"
                        variant="plain"
                        v-bind="props"
                      />
                    </template>
                    <v-list
                      :key="`${messageKey(notification)}-${notification.readByUser}`"
                      color="primary"
                      density="compact"
                      item-props
                      :items="getAllowedActions(notification)"
                      menu
                      @click:select="action => updateNotification(action, notification)"
                    />
                  </v-menu>
                </div>
              </div>
            </li>
          </ul>
          <div v-if="!isLoading && totalCount > pageSize" class="py-2 text-center">
            <v-tooltip
              id="show-more-tooltip"
              aria-roledescription="tooltip"
              attach
              content-class="bg-white elevation-1 text-primary"
              eager
              open-delay="200"
              :text="trim(`${hasMorePages ? '' : 'All messages loaded.'} Showing ${size(filteredNotifications)} of ${totalCount}`)"
            >
              <template #activator="{props}">
                <v-btn
                  id="show-more-btn"
                  v-bind="props"
                  aria-describedby="show-more-tooltip"
                  :aria-disabled="isFetchingMore || !hasMorePages"
                  :class="{'opacity-30': isFetchingMore || !hasMorePages}"
                  color="primary"
                  :loading="isFetchingMore"
                  :ripple="hasMorePages"
                  text="Show More"
                  variant="text"
                  @click="showMore"
                />
              </template>
            </v-tooltip>
          </div>
        </section>
      </v-col>
      <v-col
        cols="12"
        lg="9"
        md="8"
        sm="7"
      >
        <section id="message-detail" aria-labelledby="detail-header" class="message-detail pl-md-6">
          <h2 v-if="!selectedNotification && !isLoading" id="detail-header" class="font-size-20 font-weight-regular text-medium-emphasis">
            No messages {{ size(filteredNotifications) ? 'selected' : '' }}
          </h2>
          <div v-if="selectedMessage">
            <div class="message-title">
              <h2 id="detail-header" class="font-size-20 ">{{ messageTitle(selectedMessage) }}</h2>
            </div>
            <div class="d-flex align-center">
              <AcademicTimelineCategory
                :key="`${selectedMessage.type}-${selectedMessage.id}`"
                class="mr-2 mr-md-3"
                id-prefix="message-detail"
                :label="messageLabel(selectedMessage)"
                :message="selectedMessage"
              />
              <router-link
                v-if="get(selectedMessage, 'student')"
                id="link-to-timeline-message"
                class="d-inline-block"
                :to="`${studentRoutePath(selectedMessage.student.uid, currentUser.inDemoMode)}#${permalinkAnchor(selectedNotification)}`"
              >
                <v-icon class="account-icon mr-1" :icon="mdiAccountCircle" size="1.25rem" />
                <span :id="`student-name-${selectedMessage.type}-${selectedMessage.id}`">{{ selectedMessage.student.name }}</span>
              </router-link>
              <span v-if="get(selectedMessage, 'student.sid')" :id="`student-sid-${selectedMessage.type}-${selectedMessage.id}`">
                &ThickSpace;({{ selectedMessage.student.sid }})
              </span>
            </div>
            <div class="d-flex">
              <AdvisingNote
                v-if="includes(['eForm', 'note'], selectedMessage.type)"
                :key="`message-${selectedMessage.type}-${selectedMessage.id}`"
                :is-open="true"
                :note="selectedMessage"
              />
              <AdvisingAppointment
                v-if="selectedMessage.type === 'appointment'"
                :key="`message-${selectedMessage.type}-${selectedMessage.id}`"
                :appointment="selectedMessage"
                :is-open="true"
                :on-click-open="noop"
                :student="selectedMessage.student || {}"
              />
              <footer
                class="pl-4 pl-md-6"
              >
                <div v-if="selectedMessageAuthor && 'eForm' !== selectedMessage.type" class="pb-2 pl-2">
                  <span v-if="'note' === selectedMessage.type" class="font-size-14 text-medium-emphasis">Created by:</span>
                  <AuthorDetails
                    :key="`author-${selectedMessage.type}-${selectedMessage.id}`"
                    activator-class="font-size-14"
                    :author="selectedMessageAuthor"
                    :id-prefix="`${selectedMessage.type}-${selectedMessage.id}`"
                    :peer-advising-department-id="selectedMessage.peerAdvisingDepartmentId"
                  />
                </div>
                <div
                  class="text-no-wrap pb-2 pl-2"
                >
                  <div>
                    <div v-if="selectedMessage.createdAt" :class="{'pb-2': !shouldDisplayUpdatedAt(selectedMessage)}">
                      <div :aria-hidden="true" class="text-medium-emphasis font-size-14">{{ selectedMessage.type === 'appointment' ? 'Appt Date' : 'Created' }}:</div>
                      <TimelineDate
                        :id="`expanded-${selectedMessage.type}-${selectedMessage.id}-created-at`"
                        :date="selectedMessage.startsAt || selectedMessage.createdAt"
                        :sr-prefix="selectedMessage.type === 'appointment' ? 'Appointment date' : 'Created on'"
                        :include-time-of-day="(selectedMessage.createdAt.length > 10) && (selectedMessage.type !== 'appointment')"
                      />
                    </div>
                    <div v-if="shouldDisplayUpdatedAt(selectedMessage)">
                      <div :aria-hidden="true" class="pt-2 text-medium-emphasis font-size-14">Updated:</div>
                      <TimelineDate
                        :id="`expanded-${selectedMessage.type}-${selectedMessage.id}-updated-at`"
                        :date="selectedMessage.updatedAt"
                        :include-time-of-day="selectedMessage.updatedAt.length > 10"
                        class="mb-2"
                        sr-prefix="Last updated on"
                      />
                    </div>
                    <div v-if="selectedMessage.setDate">
                      <div class="pt-2 text-medium-emphasis font-size-14">Set Date:</div>
                      <TimelineDate
                        :id="`expanded-${selectedMessage.type}-${selectedMessage.id}-set-date`"
                        :date="selectedMessage.setDate"
                        class="mb-2"
                      />
                    </div>
                    <span v-if="!selectedMessage.updatedAt && !selectedMessage.createdAt" class="sr-only">No last-updated date</span>
                  </div>
                </div>
              </footer>
            </div>
            <AdvisingComments v-if="commentsEnabled(selectedMessage)" class="pt-2" :parent="selectedMessage" />
          </div>
        </section>
      </v-col>
    </v-row>
  </v-container>
</template>

<script setup lang="ts">
import {computed, onMounted, onUnmounted, ref, watch} from 'vue'
import {DateTime} from 'luxon'
import {every, filter, find, findIndex, get, includes, intersection, isEmpty, keyBy, last, map, noop, orderBy, reject, size, sumBy, trim} from 'lodash'
import {mdiAccountCircle, mdiDotsHorizontalCircleOutline} from '@mdi/js'
import AcademicTimelineCategory from '@/components/student/profile/academic-timeline/AcademicTimelineCategory.vue'
import AdvisingAppointment from '@/components/appointment/AdvisingAppointment'
import AdvisingNote from '@/components/note/AdvisingNote'
import AdvisingComments from '@/components/comment/AdvisingComments'
import AuthorDetails from '@/components/note/AuthorDetails'
import MessageFilters from '@/components/notification/MessageFilters'
import TimelineDate from '@/components/student/profile/TimelineDate'
import {archiveUserTags, getArchivedUserTags, listUserTags, markUserTagsRead, markUserTagsUnread, unarchiveUserTags} from '@/api/user-tags.ts'
import {shouldDisplayUpdatedAt, stripHtmlAndSummarize, summarizeNoteForAcademicTimeline} from '@/lib/note.ts'
import {alertScreenReader, pluralize, putFocusNextTick, studentRoutePath} from '@/lib/utils'
import {useContextStore} from '@/stores/context'

const contextStore = useContextStore()
const currentUser = contextStore.currentUser

const archivePage = ref({loaded: 0, total: 0})
const archivedNotifications = ref(undefined)
const filtersApplied = ref<string[]>(['all'])
const filteredNotifications = computed(() => {
  const visibleNotifications = showingArchive.value ? archivedNotifications.value : notifications.value
  return filter(visibleNotifications, matchesFilters)
})
const hasMorePages = computed(() => {
  const page = showingArchive.value ? archivePage.value : inboxPage.value
  return page.loaded < page.total
})
const inboxPage = ref({loaded: 0, total: 0})
const isFetchingMore = ref(false)
const isLoading = ref(false)
const isSaving = ref(false)
// The "New" label follows the filters, counting unread messages of the selected types across every page, loaded or not.
const newMessageCount = computed(() => {
  if (includes(filtersApplied.value, 'read')) {
    return 0
  }
  const typeFilters = intersection(filtersApplied.value, Object.keys(MESSAGE_TYPES))
  return isEmpty(typeFilters)
    ? currentUser.myUnreadMessageCount
    : sumBy(typeFilters, type => get(unreadCountByType.value, type, 0))
})
const notifications = ref(undefined)
const pageSize = ref(10)
const selectedNotification = ref(undefined)
const selectedMessage = computed(() => get(selectedNotification.value, 'object'))
const selectedMessageAuthor = computed(() => get(selectedMessage.value, 'author') || get(selectedMessage.value, 'advisor'))
const showingArchive = ref(false)
const totalCount = computed(() => showingArchive.value ? archivePage.value.total : inboxPage.value.total)
const unreadCountByType = ref<Record<string, number>>({})

const MESSAGE_TYPES = {
  appointment: {name: 'Appointment'},
  eForm: {name: 'eForm'},
  note: {name: 'Advising Note'}
}
const NOTIFICATION_ACTIONS = {
  archive: {execute: archiveUserTags, announcement: 'Message archived'},
  read: {execute: markUserTagsRead, announcement: 'Message marked read'},
  unarchive: {execute: unarchiveUserTags, announcement: 'Message moved out of the archive'},
  unread: {execute: markUserTagsUnread, announcement: 'Message marked unread'}
}
const TODAY = DateTime.now()

contextStore.loadingStart()

onMounted(() => {
  refreshList().then(() => {
    contextStore.loadingComplete()
  })
  contextStore.setEventHandler('comment-added', onSaveComment)
  contextStore.setEventHandler('comment-updated', onSaveComment)
  contextStore.setEventHandler('note-updated', onSaveComment)
})

onUnmounted(() => contextStore.removeEventHandler('note-updated'))

watch(filtersApplied, () => {
  if (selectedNotification.value && !includes(filteredNotifications.value, selectedNotification.value)) {
    selectedNotification.value = undefined
  }
  alertScreenReader(`Showing ${pluralize('message', size(filteredNotifications.value))}`)
})

const applyUpdatedTags = (notification, data) => {
  const updatedById = keyBy(data.userTags, 'id')
  notification.userTags = map(notification.userTags, tag => updatedById[tag.id] || tag)
  notification.archivedByUser = every(notification.userTags, 'archivedByUser')
  notification.readByUser = every(notification.userTags, 'readByUser')
  currentUser.myUnreadMessageCount = data.myUnreadMessageCount
  unreadCountByType.value = data.myUnreadMessageCountByType
}

const authorName = notification => {
  // Who wrote the newest mention of the user
  const message = notification.object
  const taggedObjectId = notification.userTags[0].objectId
  const mention = isNewestTagInRecord(notification) ? message : find(message.comments, {id: taggedObjectId})
  return get(mention, 'author.name') || get(message, 'author.name') || get(message, 'advisor.name')
}

const commentsEnabled = message => {
  return includes(['appointment', 'eForm'], message.type) || (message.type === 'note' && !message.legacySource)
}

const dateOrTime = isoDate => {
  const localDate = DateTime.fromISO(isoDate).setZone(contextStore.config.timezone)
  let format
  if (localDate.hasSame(TODAY, 'day')) {
    format = 'h:mma'
  } else if (localDate.hasSame(TODAY, 'year')) {
    format = 'MMM d'
  } else {
    format = 'MMM d, yyyy'
  }
  return localDate.toFormat(format)
}

const getAllowedActions = notification => {
  if (notification.archivedByUser) {
    return [{title: 'Unarchive', value: 'unarchive'}]
  }
  return [
    {title: 'Archive', value: 'archive'},
    notification.readByUser ? {title: 'Mark Unread', value: 'unread'} : {title: 'Mark Read', value: 'read'}
  ]
}

const isNewer = (a, b) => a.createdAt > b.createdAt || (a.createdAt === b.createdAt && newestTagId(a) > newestTagId(b))

// A note's own tags have object type 'note' and the note's id. Any other tag sits in one of the record's comments.
const isNewestTagInRecord = notification => {
  const newestTag = notification.userTags[0]
  return newestTag.objectType === 'note' && newestTag.objectId === notification.object.id
}

const isSelected = notification => !!selectedNotification.value && messageKey(selectedNotification.value) === messageKey(notification)

const matchesFilters = message => {
  if (includes(filtersApplied.value, 'all')) {
    return true
  }
  if (includes(filtersApplied.value, 'read') && !message.readByUser) {
    return false
  }
  if (includes(filtersApplied.value, 'unread') && message.readByUser) {
    return false
  }
  const typeFilters = intersection(filtersApplied.value, Object.keys(MESSAGE_TYPES))
  return isEmpty(typeFilters) || includes(typeFilters, message.object.type)
}

const messageDate = message => message.startsAt || message.createdAt

const messageKey = notification => `${notification.object.type}-${notification.object.id}`

const messageLabel = message => {
  return message.type === 'note' && message.peerAdvisingDepartmentId ? 'Peer Note' : MESSAGE_TYPES[message.type].name
}

const messageText = message => message.body || message.message || ''

const messageTitle = message => {
  if (message.type === 'note') {
    return message.subject
  }
  if (message.type === 'appointment') {
    return message.appointmentTitle ? stripHtmlAndSummarize(message.appointmentTitle) : MESSAGE_TYPES.appointment.name
  }
  return summarizeNoteForAcademicTimeline(message, true)
}

const moveBetweenLists = notification => {
  // Archiving moves a notification from the inbox to the archive, and unarchiving moves it back.
  const key = messageKey(notification)
  const index = findIndex(filteredNotifications.value, n => messageKey(n) === key)
  const [fromList, fromPage, toList, toPage] = notification.archivedByUser
    ? [notifications, inboxPage, archivedNotifications, archivePage]
    : [archivedNotifications, archivePage, notifications, inboxPage]
  fromList.value = reject(fromList.value, n => messageKey(n) === key)
  // Update loaded and total counts for the list it was removed from.
  fromPage.value = {loaded: fromPage.value.loaded - 1, total: fromPage.value.total - 1}
  if (toList.value) {
    const wasFullyLoaded = toPage.value.loaded >= toPage.value.total
    const oldestLoaded = last(toList.value)
    if (wasFullyLoaded || !oldestLoaded || isNewer(notification, oldestLoaded)) {
      toList.value = orderBy([...toList.value, notification], ['createdAt', newestTagId], ['desc', 'desc'])
      // Update loaded and total counts for the list it was added to.
      toPage.value = {loaded: toPage.value.loaded + 1, total: toPage.value.total + 1}
    } else {
      // An older item belongs to a page not fetched yet.
      toPage.value = {...toPage.value, total: toPage.value.total + 1}
    }
  }
  if (isSelected(notification)) {
    selectedNotification.value = undefined
  }
  const neighbor = filteredNotifications.value[index] || filteredNotifications.value[index - 1]
  putFocusNextTick(neighbor ? `${messageKey(neighbor)}-select-btn` : 'toggle-archive-btn')
}

const newestTagId = notification => notification.userTags[0].id

const onSaveComment = comment => {
  const commentParentId = comment.parentNoteId || comment.parentId
  isSaving.value = true
  if (commentParentId === get(selectedNotification.value, 'object.id')) {
    const index = findIndex(selectedNotification.value.object.comments, {id: comment.id})
    if (index >= 0) {
      selectedNotification.value.object.comments.splice(index, 1, comment)
    } else {
      selectedNotification.value.object.comments.push(comment)
    }
  }
  refreshList().then(() => isSaving.value = false)
}

const onToggleArchive = () => {
  showingArchive.value = !showingArchive.value
  if (showingArchive.value && !archivedNotifications.value) {
    isLoading.value = true
    getArchivedUserTags(0).then(data => {
      archivedNotifications.value = filter(data.archived, 'object')
      archivePage.value = {loaded: size(data.archived), total: data.totalCount}
      pageSize.value = data.pageSize
    }).finally(() => isLoading.value = false)
  }
}

const permalinkAnchor = notification => {
  // Link to the newest mention: the record itself, or the comment that holds the tag.
  const message = notification.object
  const messageAnchor = `timeline-${message.type}-${message.id}`
  return isNewestTagInRecord(notification) ? messageAnchor : `${messageAnchor}_comment-${notification.userTags[0].objectId}`
}

const refreshList = () => {
  isLoading.value = true
  return listUserTags(0).then(data => {
    notifications.value = filter(data.notifications, 'object')
    inboxPage.value = {loaded: size(data.notifications), total: data.totalCount}
    pageSize.value = data.pageSize
    unreadCountByType.value = data.myUnreadMessageCountByType
    if (selectedNotification.value) {
      selectedNotification.value = find(notifications.value, isSelected)
    }
  }).finally(() => isLoading.value = false)
}

const showDetail = notification => {
  selectedNotification.value = notification
  if (!notification.readByUser) {
    markUserTagsRead(map(notification.userTags, 'id')).then(data => {
      applyUpdatedTags(notification, data)
    })
  }
}

const showMore = () => {
  if (isFetchingMore.value || !hasMorePages.value) {
    return false
  }
  const isArchive = showingArchive.value
  const [list, page, fetchPage, key] = isArchive
    ? [archivedNotifications, archivePage, getArchivedUserTags, 'archived']
    : [notifications, inboxPage, listUserTags, 'notifications']
  isFetchingMore.value = true
  fetchPage(page.value.loaded).then(data => {
    // A new tag since the last page moves its item to the top and pushes the rest down, so a page can repeat an item.
    const shownKeys = new Set(map(filter(list.value, 'object'), messageKey))
    const added = filter(data[key], notification => notification.object && !shownKeys.has(messageKey(notification)))
    list.value = [...list.value, ...added]
    page.value = {loaded: page.value.loaded + size(data[key]), total: data.totalCount}
    const firstShown = find(added, matchesFilters)
    if (firstShown) {
      putFocusNextTick(`${messageKey(firstShown)}-select-btn`)
    }
    alertScreenReader(`${pluralize('more message', size(added))} loaded`)
  }).finally(() => isFetchingMore.value = false)
}

const updateNotification = (actionOption, notification) => {
  if (actionOption.value) {
    const action = NOTIFICATION_ACTIONS[actionOption.id]
    if (action && action.execute) {
      action.execute(map(notification.userTags, 'id')).then(data => {
        const previouslyArchived = notification.archivedByUser
        applyUpdatedTags(notification, data)
        if (previouslyArchived !== notification.archivedByUser) {
          moveBetweenLists(notification)
        }
        alertScreenReader(action.announcement)
      })
    }
  }
}
</script>

<style scoped>
.account-icon {
  margin-top: -2px;
}
.context-menu-btn {
  margin-top: -0.125rem
}
/* Truncate to two lines with an ellipsis. */
.line-clamp-2 {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  overflow: hidden;
  overflow-wrap: anywhere;
}
.message-select-btn {
  color: inherit;
  font: inherit;
  letter-spacing: inherit;
  text-align: start;
  width: calc(100% - 2.5rem);
}
.message-title {
  min-height: 2.25rem;
}
.notifications-count {
  flex-grow: 1;
  min-width: 4rem;
  padding-left: 4px;
  text-align: right;
}
</style>

<style>
.message-detail .edit-note-comment {
  margin-left: -8px;
  width: 100% !important;
}
</style>
