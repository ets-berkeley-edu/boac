import type {PeerAdvisingDepartment} from '@/lib/types'

export type PeerAdvisorNoteCount = {
  deletedAt: string | undefined,
  name: string,
  noteCount: number,
  uid: string
}

export type Month = {
  label: string,
  month: number,
  year: number
}

export interface PeerAdvisingReportTimeframe extends Month {
  noteCount: number,
  peerAdvisors: PeerAdvisorNoteCount[],
}

export type PeerAdvisingHistoricalReport = {
  label: string,
  months: PeerAdvisingReportTimeframe[]
}[]

export type PeerAdvisingManagerReport = {
  currentMonth: PeerAdvisingReportTimeframe,
  distinctPeerAdvisorAuthors: number,
  noteTemplates: {
    id: number,
    title: string,
    usageCount: number
  }[],
  noteTopics: {
    id: number,
    topic: string,
    usageCount: number
  }[],
  peerAdvisingDepartment: PeerAdvisingDepartment,
  totalPeerAdvisingNoteCount: number
}

export type PeerAdvisingActivityCell = {
  count: number,
  date: string,
  dayOfWeek: number,
  hour: number
}

export type PeerAdvisingActivityReport = {
  cells: PeerAdvisingActivityCell[],
  totalCount: number,
  weekStart: string
}

export type PeerAdvisingWeeklyActivityReport = {
  firstHour: number | null,
  lastHour: number | null,
  maxHourlyCount: number,
  weeks: {
    noteCount: number,
    weekStart: string
  }[]
}

export type PeerAdvisingMonthActivityReport = {
  days: {
    count: number,
    date: string
  }[],
  earliestNoteDate: string | null,
  maxDailyCount: number,
  month: string,
  totalCount: number
}

export type PeerAdvisingYearActivityReport = {
  earliestNoteDate: string | null,
  months: {
    month: number,
    noteCount: number
  }[],
  totalCount: number,
  year: number
}
