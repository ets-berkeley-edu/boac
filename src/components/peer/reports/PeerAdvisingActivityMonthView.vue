<template>
  <div id="activity-tracker-month-view">
    <Teleport :to="navTarget">
      <PeerAdvisingActivityPeriodNav
        :group-label="'Choose month'"
        :has-next="hasNextMonth"
        :has-previous="hasPreviousMonth"
        id-prefix="activity-tracker-month"
        :label="monthName"
        period-name="month"
        :total="monthTotal"
        @current="emit('update:focusDate', today)"
        @next="goToMonth(1)"
        @previous="goToMonth(-1)"
      />
    </Teleport>
    <p class="sr-only">
      Peer advising notes created per day. Darker cells mean more notes. Select a day to see its week.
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
    <div v-if="report">
      <p id="activity-tracker-month-summary" class="sr-only">{{ summary }}</p>
      <div class="mb-1" style="height: 4px">
        <v-progress-linear
          v-if="isLoading"
          aria-label="Loading month"
          color="primary"
          indeterminate
        />
      </div>
      <table
        id="activity-tracker-month-grid"
        :aria-busy="isLoading"
        class="activity-month-grid"
      >
        <caption class="sr-only">Notes per day, {{ gridMonthName }}. Select a day to open its week.</caption>
        <thead>
          <tr>
            <th
              v-for="(day, dayOfWeek) in DAY_NAMES"
              :key="day"
              scope="col"
            >
              <span aria-hidden="true">{{ day }}</span>
              <span class="sr-only">{{ DAY_FULL_NAMES[dayOfWeek] }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(week, weekIndex) in weeks" :key="weekIndex">
            <td v-for="(cell, cellIndex) in week" :key="cellIndex">
              <!-- The accessible name is built from the visible text, plus hidden words, so that it contains what is shown. -->
              <button
                v-if="cell"
                class="activity-month-cell"
                :style="{backgroundColor: cell.color, color: cell.textColor}"
                type="button"
                @click="emit('open-week', cell.date)"
              >
                <span class="activity-month-day">{{ cell.day }}<span class="sr-only">{{ `, ${cell.weekdayAndMonth}. ` }}</span></span>
                <span v-if="cell.count" class="activity-month-count">{{ cell.count }}<span class="sr-only">{{ cell.count === 1 ? ' note. ' : ' notes. ' }}</span></span>
                <span v-else class="sr-only">{{ '0 notes. ' }}</span>
                <span class="sr-only">Show this week.</span>
              </button>
            </td>
          </tr>
        </tbody>
      </table>
      <div aria-hidden="true" class="align-center d-flex mt-3">
        <span class="mr-2">0</span>
        <div class="activity-month-legend" :style="{background: legendGradient}" />
        <span class="ml-2">{{ legendMax }}</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import {DateTime} from 'luxon'
import {computed, onMounted, ref, watch} from 'vue'
import type {PropType} from 'vue'
import {chunk, map, maxBy, range} from 'lodash'
import {getPeerAdvisingMonthActivityReport} from '@/api/peer-advising-reports'
import PeerAdvisingActivityPeriodNav from '@/components/peer/reports/PeerAdvisingActivityPeriodNav.vue'
import {HEAT_MAP_STOPS, heatMapColor, readableTextColor} from '@/lib/heat-map-colors'
import type {PeerAdvisingDepartment} from '@/lib/types'
import type {PeerAdvisingMonthActivityReport} from '@/lib/types-peer-advising'
import {alertScreenReader, pluralize} from '@/lib/utils'

const props = defineProps({
  // Where in the page to show the navigator.
  navTarget: {
    required: true,
    type: Object as PropType<HTMLElement>
  },
  // Any date in the month to show.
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

const emit = defineEmits(['open-week', 'update:focusDate'])

const DAY_NAMES = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const DAY_FULL_NAMES = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
const EMPTY_CELL_COLOR = '#fff'
const EMPTY_CELL_TEXT_COLOR = '#212529'

const isLoading = ref(false)
const report = ref<PeerAdvisingMonthActivityReport | undefined>(undefined)

const month = computed(() => props.focusDate.slice(0, 7))
const monthName = computed(() => DateTime.fromISO(`${month.value}-01`).toFormat('LLLL yyyy'))
// The month the grid shows, which is the previous one until a newly chosen month has loaded.
const gridMonthName = computed(() => DateTime.fromISO(`${report.value?.month || month.value}-01`).toFormat('LLLL yyyy'))
const monthTotal = computed(() => report.value && report.value.month === month.value ? `Total: ${pluralize('note', report.value.totalCount)}` : '')
const hasPreviousMonth = computed(() => !!report.value?.earliestNoteDate && month.value > report.value.earliestNoteDate.slice(0, 7))
const hasNextMonth = computed(() => month.value < props.today.slice(0, 7))

const max = computed(() => Math.max(report.value?.maxDailyCount || 0, 1))
const legendMax = computed(() => max.value)
const legendGradient = computed(() => `linear-gradient(to right, ${HEAT_MAP_STOPS.map(([position, color]) => `${color} ${position * 100}%`).join(', ')})`)

// Calendar rows of seven, Sunday first, with null for days outside the month.
const weeks = computed(() => {
  if (!report.value) {
    return []
  }
  const leading = DateTime.fromISO(`${report.value.month}-01`).weekday % 7
  const cells = [
    ...range(leading).map(() => null),
    ...map(report.value.days, day => {
      const date = DateTime.fromISO(day.date)
      const color = day.count ? heatMapColor(day.count, max.value) : EMPTY_CELL_COLOR
      return {
        color,
        count: day.count,
        date: day.date,
        day: date.day,
        textColor: day.count ? readableTextColor(color) : EMPTY_CELL_TEXT_COLOR,
        weekdayAndMonth: date.toFormat('cccc, LLLL')
      }
    })
  ]
  while (cells.length % 7) {
    cells.push(null)
  }
  return chunk(cells, 7)
})

// The same information the colors convey, in words.
const summary = computed(() => {
  if (!report.value || report.value.month !== month.value) {
    return ''
  }
  if (!report.value.totalCount) {
    return `No peer advising notes were created in ${monthName.value}.`
  }
  const busiest = maxBy(report.value.days, 'count')
  const when = busiest ? DateTime.fromISO(busiest.date).toFormat('cccc, LLL d') : ''
  return `${pluralize('note', report.value.totalCount)} created in ${monthName.value}. Busiest day: ${when} (${pluralize('note', busiest?.count || 0)}).`
})

const goToMonth = (offset: number) => {
  const target = DateTime.fromISO(props.focusDate).plus({months: offset}).toISODate() as string
  emit('update:focusDate', target > props.today ? props.today : target)
}

const load = () => {
  const requested = month.value
  isLoading.value = true
  getPeerAdvisingMonthActivityReport(props.peerAdvisingDepartment.id, requested).then((data: PeerAdvisingMonthActivityReport) => {
    // Ignore a response that arrives after the user has moved on to another month.
    if (requested === month.value) {
      const isInitialLoad = !report.value
      report.value = data
      isLoading.value = false
      if (!isInitialLoad) {
        alertScreenReader(`Showing ${monthName.value}. ${summary.value}`)
      }
    }
  }).catch(() => {
    isLoading.value = false
  })
}

onMounted(load)
watch(month, load)
</script>

<style scoped>
.activity-month-grid {
  border-collapse: collapse;
  table-layout: fixed;
  width: 100%;
}
.activity-month-grid th {
  color: #212529;
  font-weight: normal;
  padding: 4px;
  text-align: left;
}
.activity-month-grid td {
  /* The application's global table styles remove all borders with !important. */
  border: 1px solid #e0e0e0 !important;
  height: 64px;
  padding: 0;
}
.activity-month-cell {
  align-items: flex-start;
  display: flex;
  flex-direction: column;
  height: 100%;
  justify-content: space-between;
  padding: 4px 6px;
  width: 100%;
}
.activity-month-cell:focus-visible {
  /* A white ring over a dark one is visible on both the white and the dark red cells. */
  box-shadow: inset 0 0 0 5px #212529;
  outline: 2px solid #fff;
  outline-offset: -2px;
}
.activity-month-count {
  align-self: flex-end;
  font-size: 1.1rem;
  font-weight: bold;
}
.activity-month-legend {
  border: 1px solid #757575;
  height: 14px;
  width: 240px;
}
</style>
