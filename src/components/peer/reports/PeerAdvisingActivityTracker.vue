<template>
  <div id="peer-advising-activity-tracker">
    <div class="activity-header">
      <h2 id="activity-tracker-heading" class="font-size-18 mr-3">Activity Tracker</h2>
      <!-- Each view puts its own week, month or year navigator here, so that it sits in the center of the top row. -->
      <div ref="navTarget" class="activity-nav-slot" />
      <div class="align-center d-flex justify-end">
        <label class="mr-2" for="activity-tracker-view">View</label>
        <div class="activity-view-select-wrapper">
          <select
            id="activity-tracker-view"
            v-model="view"
            class="activity-view-select"
          >
            <option v-for="option in VIEWS" :key="option.value" :value="option.value">{{ option.title }}</option>
          </select>
          <!-- Decorative: the select itself is what is announced and operated. Clicks pass through to it. -->
          <v-icon
            aria-hidden="true"
            class="activity-view-select-arrow"
            :icon="mdiMenuDown"
          />
        </div>
      </div>
    </div>
    <!-- Reserves the height of the tallest view shown so far, so the page does not resize as views load or switch. -->
    <div ref="contentRef" class="activity-content" :style="{minHeight: `${minHeight}px`}">
      <PeerAdvisingActivityWeekView
        v-if="navTarget && view === 'week'"
        :focus-date="focusDate"
        :nav-target="navTarget"
        :peer-advising-department="peerAdvisingDepartment"
        @update:focus-date="setFocusDate"
      />
      <PeerAdvisingActivityMonthView
        v-if="navTarget && view === 'month'"
        :focus-date="focusDate"
        :nav-target="navTarget"
        :peer-advising-department="peerAdvisingDepartment"
        :today="today"
        @open-week="openWeek"
        @update:focus-date="setFocusDate"
      />
      <PeerAdvisingActivityYearView
        v-if="navTarget && view === 'year'"
        :focus-date="focusDate"
        :nav-target="navTarget"
        :peer-advising-department="peerAdvisingDepartment"
        :today="today"
        @open-month="openMonth"
        @update:focus-date="setFocusDate"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import {DateTime} from 'luxon'
import {mdiMenuDown} from '@mdi/js'
import {onBeforeUnmount, onMounted, ref} from 'vue'
import type {PropType} from 'vue'
import PeerAdvisingActivityMonthView from '@/components/peer/reports/PeerAdvisingActivityMonthView.vue'
import PeerAdvisingActivityWeekView from '@/components/peer/reports/PeerAdvisingActivityWeekView.vue'
import PeerAdvisingActivityYearView from '@/components/peer/reports/PeerAdvisingActivityYearView.vue'
import type {PeerAdvisingDepartment} from '@/lib/types'
import {useContextStore} from '@/stores/context'

defineProps({
  peerAdvisingDepartment: {
    required: true,
    type: Object as PropType<PeerAdvisingDepartment>
  }
})

const VIEWS = [
  {title: 'Week', value: 'week'},
  {title: 'Month', value: 'month'},
  {title: 'Year', value: 'year'}
]

// Today in the application's time zone, which is also the zone in which the server buckets notes.
const today = DateTime.now().setZone(useContextStore().config.timezone || 'local').toISODate() as string

// About the height of the Week view, the tallest, with typical office hours. It grows if a view needs more.
const DEFAULT_MIN_HEIGHT = 680

const contentRef = ref<HTMLElement | undefined>(undefined)
const focusDate = ref(today)
const minHeight = ref(DEFAULT_MIN_HEIGHT)
const navTarget = ref<HTMLElement | undefined>(undefined)
const view = ref('week')

let resizeObserver: ResizeObserver | undefined

// Never shrink: the page keeps the height of the tallest view seen.
onMounted(() => {
  if (contentRef.value) {
    resizeObserver = new ResizeObserver(entries => {
      const height = Math.ceil(entries[0].target.getBoundingClientRect().height)
      minHeight.value = Math.max(minHeight.value, height)
    })
    resizeObserver.observe(contentRef.value)
  }
})

onBeforeUnmount(() => resizeObserver?.disconnect())

// The views share one date, so that switching views keeps your place. Nothing is shown beyond today.
const setFocusDate = (date: string) => {
  focusDate.value = date > today ? today : date
}

const openWeek = (date: string) => {
  setFocusDate(date)
  view.value = 'week'
}

const openMonth = (date: string) => {
  setFocusDate(date)
  view.value = 'month'
}
</script>

<style scoped>
/* Title at the left, the week, month or year navigator in the center, the view selector at the right. */
.activity-header {
  align-items: center;
  display: grid;
  gap: 8px;
  grid-template-columns: 1fr auto 1fr;
}
.activity-content {
  /* Keeps the margins of the views inside the reserved height, instead of collapsing through it and moving the page. */
  display: flow-root;
}
.activity-nav-slot {
  display: flex;
  justify-content: center;
  /* The date changer (40px) and the total line beneath it. */
  min-height: 64px;
}
@media (max-width: 900px) {
  .activity-header {
    grid-template-columns: 1fr;
    justify-items: start;
  }
  .activity-nav-slot {
    justify-content: flex-start;
  }
}
.activity-view-select-wrapper {
  position: relative;
}
.activity-view-select {
  /* The browser's own arrow is replaced by the icon beside it. */
  appearance: none;
  background-color: #fff;
  border: 1px solid #757575;
  border-radius: 4px;
  color: #212529;
  min-width: 120px;
  padding: 6px 32px 6px 10px;
}
.activity-view-select-arrow {
  color: #212529;
  pointer-events: none;
  position: absolute;
  right: 6px;
  top: 50%;
  transform: translateY(-50%);
}
</style>
