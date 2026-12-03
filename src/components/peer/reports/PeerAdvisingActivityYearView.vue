<template>
  <div id="activity-tracker-year-view">
    <Teleport :to="navTarget">
      <PeerAdvisingActivityPeriodNav
        :group-label="'Choose year'"
        :has-next="hasNextYear"
        :has-previous="hasPreviousYear"
        id-prefix="activity-tracker-year"
        :label="String(year)"
        period-name="year"
        :total="yearTotal"
        @current="emit('update:focusDate', today)"
        @next="goToYear(1)"
        @previous="goToYear(-1)"
      />
    </Teleport>
    <p class="sr-only">
      Peer advising notes created per month. Select a month to see its days.
    </p>
    <div v-if="!report" class="mt-8 text-center">
      <v-progress-circular
        aria-label="Loading activity data"
        color="primary"
        :indeterminate="true"
        :size="36"
        :width="7"
      />
    </div>
    <div v-if="report" @keydown.esc="hideTooltips">
      <p id="activity-tracker-year-summary" class="sr-only">{{ summary }}</p>
      <div class="mb-1" style="height: 4px">
        <v-progress-linear
          v-if="isLoading"
          aria-label="Loading year"
          color="primary"
          indeterminate
        />
      </div>
      <highcharts
        v-if="options"
        id="activity-tracker-year-chart"
        ref="chartRef"
        v-highchartsA11y
        :options="options"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import {DateTime} from 'luxon'
import {computed, onMounted, ref, watch} from 'vue'
import type {PropType} from 'vue'
import {get, map, maxBy} from 'lodash'
import type {Options} from 'highcharts'
import {useTheme} from 'vuetify'
import {getPeerAdvisingYearActivityReport} from '@/api/peer-advising-reports'
import PeerAdvisingActivityPeriodNav from '@/components/peer/reports/PeerAdvisingActivityPeriodNav.vue'
import type {PeerAdvisingDepartment} from '@/lib/types'
import type {PeerAdvisingYearActivityReport} from '@/lib/types-peer-advising'
import {alertScreenReader, pluralize} from '@/lib/utils'

const props = defineProps({
  // Where in the page to show the navigator.
  navTarget: {
    required: true,
    type: Object as PropType<HTMLElement>
  },
  // Any date in the year to show.
  focusDate: {
    required: true,
    type: String
  },
  peerAdvisingDepartment: {
    required: true,
    type: Object as PropType<PeerAdvisingDepartment>
  },
  // The current local date, which bounds navigation.
  today: {
    required: true,
    type: String
  }
})

const emit = defineEmits(['open-month', 'update:focusDate'])

// Chart text colors are set explicitly (WCAG 1.4.3: at least 4.5:1 against white), not left to Highcharts defaults.
const CHART_TEXT_STYLE = {color: '#212529', fontSize: '13px'}

const chartRef = ref()
const isLoading = ref(false)
const report = ref<PeerAdvisingYearActivityReport | undefined>(undefined)
const theme = useTheme()

const year = computed(() => Number(props.focusDate.slice(0, 4)))
const yearTotal = computed(() => report.value && report.value.year === year.value ? `Total: ${pluralize('note', report.value.totalCount)}` : '')

const hasPreviousYear = computed(() => !!report.value?.earliestNoteDate && year.value > Number(report.value.earliestNoteDate.slice(0, 4)))
const hasNextYear = computed(() => year.value < Number(props.today.slice(0, 4)))

const monthName = (month: number, forYear: number = year.value) => DateTime.fromObject({month, year: forYear}).toFormat('LLLL')

// The same information the bars show, in words.
const summary = computed(() => {
  if (!report.value || report.value.year !== year.value) {
    return ''
  }
  if (!report.value.totalCount) {
    return `No peer advising notes were created in ${year.value}.`
  }
  const busiest = maxBy(report.value.months, 'noteCount')
  return `${pluralize('note', report.value.totalCount)} created in ${year.value}. Busiest month: ${busiest ? monthName(busiest.month) : ''} (${pluralize('note', busiest?.noteCount || 0)}).`
})

// Built from the loaded report, so the previous year stays visible until a newly chosen year has loaded.
const options = computed<Options | undefined>(() => {
  if (!report.value) {
    return undefined
  }
  const reportYear = report.value.year
  const colors = theme.current.value.colors
  return {
    accessibility: {
      description: `Peer advising notes created per month in ${reportYear}. Select a column to show that month by day.`,
      keyboardNavigation: {enabled: true},
      landmarkVerbosity: 'disabled',
      point: {
        descriptionFormatter: point => get(point.options, 'custom.a11yDescription', '')
      }
    },
    chart: {height: 280, type: 'column'},
    credits: {enabled: false},
    legend: {enabled: false},
    plotOptions: {
      column: {
        borderWidth: 0,
        // Every column has at least 3:1 contrast against the page (WCAG 1.4.11).
        color: colors.primary,
        cursor: 'pointer',
        // The count is printed above each column so that bar height is never the only way to read it.
        dataLabels: {enabled: true, style: {...CHART_TEXT_STYLE, fontWeight: 'normal', textOutline: 'none'}},
        groupPadding: 0.1,
        point: {
          events: {
            click: event => {
              emit('open-month', get(event.point.options, 'custom.date'))
            }
          }
        },
        pointPadding: 0
      }
    },
    series: [
      {
        data: map(report.value.months, ({month, noteCount}) => ({
          custom: {
            a11yDescription: `${monthName(month, reportYear)} ${reportYear}: ${pluralize('note', noteCount)}. Press Enter to show this month.`,
            date: DateTime.fromObject({day: 1, month, year: reportYear}).toISODate(),
            description: `${monthName(month, reportYear)} ${reportYear}: <b>${pluralize('note', noteCount)}</b>`
          },
          y: noteCount
        })),
        name: 'Notes per month',
        type: 'column'
      }
    ],
    title: {style: {display: 'none'}, text: `Peer advising notes per month, ${reportYear}`},
    tooltip: {
      format: '{point.options.custom.description}',
      hideDelay: 500,
      outside: true,
      stickOnContact: true
    },
    xAxis: {
      categories: map(report.value.months, ({month}) => DateTime.fromObject({month}).toFormat('LLL')),
      labels: {style: CHART_TEXT_STYLE},
      title: {text: undefined}
    },
    yAxis: {
      allowDecimals: false,
      labels: {style: CHART_TEXT_STYLE},
      min: 0,
      title: {text: undefined}
    }
  }
})

const goToYear = (offset: number) => {
  const target = DateTime.fromISO(props.focusDate).plus({years: offset}).toISODate() as string
  emit('update:focusDate', target > props.today ? props.today : target)
}

// WCAG 1.4.13: tooltip content can be dismissed without moving the pointer or focus.
const hideTooltips = () => chartRef.value?.chart?.tooltip?.hide(0)

const load = () => {
  const requested = year.value
  isLoading.value = true
  getPeerAdvisingYearActivityReport(props.peerAdvisingDepartment.id, requested).then((data: PeerAdvisingYearActivityReport) => {
    // Ignore a response that arrives after the user has moved on to another year.
    if (requested === year.value) {
      const isInitialLoad = !report.value
      report.value = data
      isLoading.value = false
      if (!isInitialLoad) {
        alertScreenReader(`Showing ${year.value}. ${summary.value}`)
      }
    }
  }).catch(() => {
    isLoading.value = false
  })
}

onMounted(load)
watch(year, load)
</script>
