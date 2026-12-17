import axios from 'axios'
import type {InvalidUserTag, TagContext, TaggableUser, UserTagFilters} from '@/lib/types'
import utils from '@/api/api-utils'

export function archiveUserTags(userTagIds: number[]) {
  return updateUserTags(userTagIds, {archivedByUser: true})
}

// Looks up users the author may tag at the current cursor. The request is never cancelled, so a slow answer still finishes
// and the caller can cache it.
export function findTaggableUsers(snippet: string, context: TagContext): Promise<TaggableUser[]> {
  const url: string = `${utils.apiBaseUrl()}/api/users/taggable`
  return axios.post(url, {snippet, ...context}).then(response => response.data)
}

export function getArchivedUserTags(offset: number = 0, limit: number = 10, filters: UserTagFilters = {}) {
  return getPageOfUserTags('archived', offset, limit, filters)
}

function getPageOfUserTags(path: string, offset: number, limit: number, {messageTypes, readState}: UserTagFilters) {
  const url: string = `${utils.apiBaseUrl()}/api/user_tag/${path}`
  // Axios leaves out undefined params, and the backend reads a missing filter as "everything".
  const params = {limit, messageTypes: messageTypes?.join(',') || undefined, offset, readState}
  return axios.get(url, {params}).then(response => response.data)
}

export function listUserTags(offset: number = 0, limit: number = 10, filters: UserTagFilters = {}) {
  return getPageOfUserTags('list', offset, limit, filters)
}

export function markUserTagsRead(userTagIds: number[]) {
  return updateUserTags(userTagIds, {readByUser: true})
}

export function markUserTagsUnread(userTagIds: number[]) {
  return updateUserTags(userTagIds, {readByUser: false})
}

export function unarchiveUserTags(userTagIds: number[]) {
  return updateUserTags(userTagIds, {archivedByUser: false})
}

function updateUserTags(userTagIds: number[], changes: {archivedByUser?: boolean, readByUser?: boolean}) {
  const url: string = `${utils.apiBaseUrl()}/api/user_tags`
  return axios.patch(url, {ids: userTagIds, ...changes}).then(response => response.data)
}

// Checks the UIDs tagged in a note or comment before it is saved and returns the ones the backend would reject.
export function validateUserTags(uids: string[], context: TagContext): Promise<InvalidUserTag[]> {
  const url: string = `${utils.apiBaseUrl()}/api/users/tags/validate`
  return axios.post(url, {uids, ...context}).then(response => response.data)
}
