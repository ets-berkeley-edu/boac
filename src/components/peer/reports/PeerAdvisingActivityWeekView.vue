<template>
  <div id="activity-tracker-week-view">
    <Teleport :to="navTarget">
      <PeerAdvisingActivityPeriodNav
        :group-label="'Choose week'"
        :has-next="hasNextWeek"
        :has-previous="hasPreviousWeek"
        id-prefix="activity-tracker-week"
        :label="weekLabel"
        period-name="week"
        :total="weekTotal"
        @current="select(currentWeekStart)"
        @next="goToWeek(1)"
        @previous="goToWeek(-1)"
      />
    </Teleport>
    <p class="sr-only">
      Peer advising notes created by day and hour. Darker cells mean more notes.
    </p>
    <div v-if="!weeklyReport" class="mt-8 text-center">
      <v-progress-circular
        aria-label="Loading activity data"
        color="primary"
        :indeterminate="true"
        :size="36"
        :width="7"
      />
    </div>
    <div v-if="weeklyReport">
      <p id="activity-tracker-summary" class="sr-only">{{ weekSummary }}</p>
    </div>
    <div v-if="weeklyReport" class="mt-3" @keydown.esc="hideTooltips">
      <h3 class="font-size-16">Notes per week</h3>
      <p class="text-medium-emphasis">
        Select a column to choose a week. Weeks with no notes can be reached with the previous and next week buttons.
      </p>
      <highcharts
        v-if="weeklyOptions"
        id="activity-tracker-weekly-chart"
        ref="weeklyChartRef"
        v-highchartsA11y
        :options="weeklyOptions"
      />
    </div>
    <div v-if="weekReport" class="mt-3" @keydown.esc="hideTooltips">
      <h3 class="font-size-16">Notes by day and hour</h3>
      <div class="mb-1" style="height: 4px">
        <v-progress-linear
          v-if="isLoadingWeek"
          aria-label="Loading week"
          color="primary"
          indeterminate
        />
      </div>
      <highcharts
        v-if="gridOptions"
        id="activity-tracker-hourly-chart"
        ref="gridChartRef"
        v-highchartsA11y
        :options="gridOptions"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import {DateTime} from 'luxon'
import {computed, onMounted, ref, watch} from 'vue'
import type {PropType} from 'vue'
import {flatMap, get, keyBy, last, map, maxBy, range} from 'lodash'
import type {Options} from 'highcharts'
import {useTheme} from 'vuetify'
import PeerAdvisingActivityPeriodNav from '@/components/peer/reports/PeerAdvisingActivityPeriodNav.vue'
import {getPeerAdvisingActivityReport, getPeerAdvisingWeeklyActivityReport} from '@/api/peer-advising-reports'
import {HEAT_MAP_STOPS, heatMapColor, readableTextColor} from '@/lib/heat-map-colors'
import type {PeerAdvisingDepartment} from '@/lib/types'
import type {PeerAdvisingActivityReport, PeerAdvisingWeeklyActivityReport} from '@/lib/types-peer-advising'
import {alertScreenReader, pluralize} from '@/lib/utils'

const props = defineProps({
  // Where in the page to show the navigator.
  navTarget: {
    required: true,
    type: Object as PropType<HTMLElement>
  },
  // The date the view should show the week of; the nearest week of the last 52 if it is outside them.
  focusDate: {
    required: true,
    type: String
  },
  peerAdvisingDepartment: {
    required: true,
    type: Object as PropType<PeerAdvisingDepartment>
  }
})

const emit = defineEmits(['update:focusDate'])

// Chart text colors are set explicitly (WCAG 1.4.3: at least 4.5:1 against white), not left to Highcharts defaults.
const CHART_TEXT_COLOR = '#212529'
const CHART_TEXT_STYLE = {color: CHART_TEXT_COLOR, fontSize: '13px'}
const DAY_NAMES = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const EMPTY_CELL_BORDER_COLOR = '#e0e0e0'
// Hours shown when there are no notes to determine a range.
const DEFAULT_FIRST_HOUR = 8
const DEFAULT_LAST_HOUR = 17

const formatHour = (hour: number) => `${hour % 12 || 12} ${hour < 12 ? 'AM' : 'PM'}`
const formatWeek = (weekStart: string) => DateTime.fromISO(weekStart).toFormat('LLL d, yyyy')

const gridChartRef = ref()
const isLoadingWeek = ref(false)
const selectedWeekStart = ref<string | undefined>(undefined)
const weekReport = ref<PeerAdvisingActivityReport | undefined>(undefined)
const weeklyChartRef = ref()
const weeklyReport = ref<PeerAdvisingWeeklyActivityReport | undefined>(undefined)
const theme = useTheme()

const weekStarts = computed<string[]>(() => map(weeklyReport.value?.weeks, 'weekStart'))
const currentWeekStart = computed(() => last(weekStarts.value))
const selectedIndex = computed(() => selectedWeekStart.value ? weekStarts.value.indexOf(selectedWeekStart.value) : -1)
const hasPreviousWeek = computed(() => selectedIndex.value > 0)
const hasNextWeek = computed(() => selectedIndex.value >= 0 && selectedIndex.value < weekStarts.value.length - 1)

const gridHours = computed(() => range(
  weeklyReport.value?.firstHour ?? DEFAULT_FIRST_HOUR,
  (weeklyReport.value?.lastHour ?? DEFAULT_LAST_HOUR) + 1
))
const countsByDayAndHour = computed(() => keyBy(weekReport.value?.cells, cell => `${cell.dayOfWeek}-${cell.hour}`))

const weekLabel = computed(() => {
  if (!selectedWeekStart.value) {
    return ''
  }
  const start = DateTime.fromISO(selectedWeekStart.value)
  return `${start.toFormat('LLL d')} – ${start.plus({days: 6}).toFormat('LLL d, yyyy')}`
})

const weekTotal = computed(() => {
  const loaded = weekReport.value && weekReport.value.weekStart === selectedWeekStart.value
  return loaded && weekReport.value ? `Total: ${pluralize('note', weekReport.value.totalCount)}` : ''
})

// The same information the heat map conveys with color, in words.
const weekSummary = computed(() => {
  const report = weekReport.value
  if (!report || report.weekStart !== selectedWeekStart.value) {
    return ''
  }
  if (!report.totalCount) {
    return 'No peer advising notes were created this week.'
  }
  const busiest = maxBy(report.cells, 'count')
  const when = busiest ? `${DateTime.fromISO(busiest.date).toFormat('cccc, LLL d')} at ${formatHour(busiest.hour)}` : ''
  return `${pluralize('note', report.totalCount)} created this week. Busiest hour: ${when} (${pluralize('note', busiest?.count || 0)}).`
})

const getCount = (dayOfWeek: number, hour: number): number => get(countsByDayAndHour.value, [`${dayOfWeek}-${hour}`, 'count'], 0)

const weeklyOptions = computed<Options | undefined>(() => {
  if (!weeklyReport.value) {
    return undefined
  }
  const colors = theme.current.value.colors
  const weeks = weeklyReport.value.weeks
  return {
    accessibility: {
      description: 'Peer advising notes created per week. Select a column to show that week by day and hour.',
      keyboardNavigation: {enabled: true},
      landmarkVerbosity: 'disabled',
      point: {
        descriptionFormatter: point => get(point.options, 'custom.a11yDescription', '')
      }
    },
    chart: {height: 140, type: 'column'},
    credits: {enabled: false},
    legend: {enabled: false},
    plotOptions: {
      column: {
        borderWidth: 0,
        // Every column has at least 3:1 contrast against the page (WCAG 1.4.11).
        color: colors.primary,
        cursor: 'pointer',
        groupPadding: 0.05,
        point: {
          events: {
            click: event => {
              select(get(event.point.options, 'custom.weekStart'))
            }
          }
        },
        pointPadding: 0
      }
    },
    series: [
      {
        data: map(weeks, week => ({
          custom: {
            a11yDescription: `Week of ${formatWeek(week.weekStart)}: ${pluralize('note', week.noteCount)}. Press Enter to show this week.`,
            description: `Week of ${formatWeek(week.weekStart)}: <b>${pluralize('note', week.noteCount)}</b>`,
            weekStart: week.weekStart
          },
          y: week.noteCount
        })),
        name: 'Notes per week',
        type: 'column'
      }
    ],
    title: {style: {display: 'none'}, text: 'Peer advising notes per week'},
    tooltip: {
      format: '{point.options.custom.description}',
      hideDelay: 500,
      outside: true,
      stickOnContact: true
    },
    xAxis: {
      categories: map(weeks, week => DateTime.fromISO(week.weekStart).toFormat('LLL d')),
      labels: {step: 4, style: CHART_TEXT_STYLE},
      // Outline the selected week, including a week with no notes and therefore no column. The outline, not the
      // fill, carries the 3:1 contrast required of a state indicator.
      plotBands: selectedIndex.value < 0 ? [] : [
        {
          borderColor: colors.quaternary,
          borderWidth: 2,
          color: colors['chart-series-2'],
          from: selectedIndex.value - 0.5,
          to: selectedIndex.value + 0.5,
          zIndex: 0
        }
      ],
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

const gridOptions = computed<Options | undefined>(() => {
  if (!weekReport.value || !weeklyReport.value) {
    return undefined
  }
  const weekStart = DateTime.fromISO(weekReport.value.weekStart)
  const hours = gridHours.value
  const max = Math.max(weeklyReport.value.maxHourlyCount, 1)
  return {
    accessibility: {
      description: 'Peer advising notes created in the selected week, by day and hour.',
      keyboardNavigation: {enabled: true},
      landmarkVerbosity: 'disabled',
      point: {
        descriptionFormatter: point => get(point.options, 'custom.a11yDescription', '')
      }
    },
    chart: {height: hours.length * 28 + 128, type: 'heatmap'},
    colorAxis: {
      labels: {style: CHART_TEXT_STYLE},
      max,
      min: 0,
      stops: HEAT_MAP_STOPS,
      // End the legend exactly at the busiest hour, as the cell colors do, instead of at a rounded tick.
      tickPositions: [0, max]
    },
    credits: {enabled: false},
    legend: {align: 'center', itemStyle: CHART_TEXT_STYLE, symbolWidth: 240, verticalAlign: 'bottom'},
    series: [
      {
        borderColor: '#fff',
        borderWidth: 1,
        // The count is printed in each cell so that color is never the only way to read it (WCAG 1.4.1).
        dataLabels: {
          enabled: true,
          format: '{point.value}',
          style: {fontSize: '13px', fontWeight: 'normal', textOutline: 'none'}
        },
        data: flatMap(range(7), dayOfWeek => map(hours, (hour, y) => {
          const count = getCount(dayOfWeek, hour)
          const color = count ? heatMapColor(count, max) : '#fff'
          const date = weekStart.plus({days: dayOfWeek})
          return {
            // Zero is drawn as an empty, unlabeled cell, not as the palest color of the scale.
            borderColor: count ? undefined : EMPTY_CELL_BORDER_COLOR,
            color,
            custom: {
              a11yDescription: `${date.toFormat('cccc, LLL d')}, ${formatHour(hour)}: ${pluralize('note', count)}`,
              description: `<b>${date.toFormat('ccc, LLL d')}, ${formatHour(hour)}</b><br>${pluralize('note', count)}`
            },
            dataLabels: {color: readableTextColor(color), enabled: count > 0},
            value: count,
            x: dayOfWeek,
            y
          }
        })),
        name: 'Notes created',
        type: 'heatmap'
      }
    ],
    title: {style: {display: 'none'}, text: 'Peer advising notes by day and hour'},
    tooltip: {
      format: '{point.options.custom.description}',
      hideDelay: 500,
      outside: true,
      stickOnContact: true
    },
    xAxis: {
      // The day, with its date beneath: "Sun" over "Oct 4".
      categories: map(DAY_NAMES, (name, dayOfWeek) => `${name}<br/>${weekStart.plus({days: dayOfWeek}).toFormat('LLL d')}`),
      labels: {style: CHART_TEXT_STYLE},
      lineWidth: 0,
      opposite: true,
      tickLength: 0,
      title: {text: undefined}
    },
    yAxis: {
      categories: map(hours, formatHour),
      gridLineWidth: 0,
      labels: {style: CHART_TEXT_STYLE},
      reversed: true,
      title: {text: undefined}
    }
  }
})

// A choice made by the user, as opposed to the week first shown.
const select = (weekStart: string | undefined) => {
  if (weekStart) {
    selectedWeekStart.value = weekStart
    emit('update:focusDate', weekStart)
  }
}

const goToWeek = (offset: number) => select(weekStarts.value[selectedIndex.value + offset])

const weekOf = (date: string) => {
  const day = DateTime.fromISO(date)
  return day.minus({days: day.weekday % 7}).toISODate() as string
}

// WCAG 1.4.13: tooltip content can be dismissed without moving the pointer or focus.
const hideTooltips = () => {
  [weeklyChartRef, gridChartRef].forEach(chartRef => chartRef.value?.chart?.tooltip?.hide(0))
}

onMounted(() => {
  getPeerAdvisingWeeklyActivityReport(props.peerAdvisingDepartment.id).then((data: PeerAdvisingWeeklyActivityReport) => {
    weeklyReport.value = data
    const first = data.weeks[0].weekStart
    const latest = last(data.weeks)?.weekStart as string
    const focusWeek = weekOf(props.focusDate)
    selectedWeekStart.value = focusWeek < first ? first : focusWeek > latest ? latest : focusWeek
  })
})

watch(selectedWeekStart, weekStart => {
  if (weekStart) {
    isLoadingWeek.value = true
    getPeerAdvisingActivityReport(props.peerAdvisingDepartment.id, weekStart).then((data: PeerAdvisingActivityReport) => {
      // Ignore a response that arrives after the user has moved on to another week.
      if (data.weekStart === selectedWeekStart.value) {
        // WCAG 4.1.3: announce the new week, but not the initial load.
        const isInitialLoad = !weekReport.value
        weekReport.value = data
        isLoadingWeek.value = false
        if (!isInitialLoad) {
          alertScreenReader(`Showing ${weekLabel.value}. ${weekSummary.value}`)
        }
      }
    }).catch(() => {
      isLoadingWeek.value = false
    })
  }
})
</script>
