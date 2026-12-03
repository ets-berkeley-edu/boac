import axios from 'axios'
import fileDownload from 'js-file-download'
import utils from '@/api/api-utils'
import type {PeerAdvisingDepartment} from '@/lib/types'
import {normalizeId} from '@/lib/utils'

export function downloadPeerAdvisingNotes(peerAdvisingDepartment: PeerAdvisingDepartment) {
  const url: string = `${utils.apiBaseUrl()}/api/peer_advising/${peerAdvisingDepartment.id}/notes/csv`
  return axios.post(url).then(response => {
    const csvFilename = `peer-advising-${normalizeId(peerAdvisingDepartment.name)}`
    const filename = utils.createDownloadFilename(csvFilename, 'csv')
    return fileDownload(response.data, filename)
  })
}

export function getPeerAdvisingHistoricalReport(peerAdvisingDepartmentId: number) {
  const url: string = `${utils.apiBaseUrl()}/api/peer_advising/${peerAdvisingDepartmentId}/report/historical`
  return axios.get(url).then(response => response.data)
}

export function getPeerAdvisingNotesReport(peerAdvisingDepartmentId: number) {
  const url: string = `${utils.apiBaseUrl()}/api/peer_advising/${peerAdvisingDepartmentId}/report/notes`
  return axios.get(url).then(response => response.data)
}

export function getPeerAdvisingActivityReport(peerAdvisingDepartmentId: number, weekStart: string) {
  const url: string = `${utils.apiBaseUrl()}/api/peer_advising/${peerAdvisingDepartmentId}/report/activity`
  return axios.get(url, {params: {weekStart}}).then(response => response.data)
}

export function getPeerAdvisingWeeklyActivityReport(peerAdvisingDepartmentId: number) {
  const url: string = `${utils.apiBaseUrl()}/api/peer_advising/${peerAdvisingDepartmentId}/report/activity/weekly`
  return axios.get(url).then(response => response.data)
}

export function getPeerAdvisingMonthActivityReport(peerAdvisingDepartmentId: number, month: string) {
  const url: string = `${utils.apiBaseUrl()}/api/peer_advising/${peerAdvisingDepartmentId}/report/activity/month`
  return axios.get(url, {params: {month}}).then(response => response.data)
}

export function getPeerAdvisingYearActivityReport(peerAdvisingDepartmentId: number, year: number) {
  const url: string = `${utils.apiBaseUrl()}/api/peer_advising/${peerAdvisingDepartmentId}/report/activity/year`
  return axios.get(url, {params: {year}}).then(response => response.data)
}
