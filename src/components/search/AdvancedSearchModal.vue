<template>
  <div>
    <v-tooltip
      id="advanced-search-btn-tooltip"
      aria-hidden="true"
      aria-roledescription="tooltip"
      location="bottom"
      text="Advanced search options"
    >
      <template #activator="{props}">
        <v-btn
          id="search-options-panel-toggle"
          v-bind="props"
          aria-describedby="advanced-search-btn-tooltip"
          aria-label="Open Advanced Search dialog"
          class="px-1"
          :class="{'border-0': !isFocusAdvSearchButton}"
          clearable
          color="white"
          :disabled="searchStore.isSearching"
          height="2.875rem"
          min-height="2.875rem"
          :min-width="$vuetify.display.xs ? 36 : 46"
          variant="text"
          :width="$vuetify.display.xs ? 36 : 46"
          @click="openAdvancedSearch"
          @focusin="() => isFocusAdvSearchButton = true"
          @focusout="() => isFocusAdvSearchButton = false"
        >
          <v-icon :icon="mdiTune" size="large" />
        </v-btn>
      </template>
    </v-tooltip>
    <v-dialog
      id="advanced-search-modal"
      aria-labelledby="advanced-search-header"
      :fullscreen="$vuetify.display.width < 700"
      :model-value="searchStore.showAdvancedSearch"
      persistent
      scrollable
      @update:model-value="searchStore.setShowAdvancedSearch"
    >
      <v-card
        class="modal-content"
        max-width="50rem"
        width="80vw"
      >
        <FocusLock :disabled="isFocusLockDisabled" @keydown.esc="cancel">
          <v-card-title>
            <AdvancedSearchModalHeader :on-click-close="cancel" />
          </v-card-title>
          <v-card-text class="modal-body">
            <div class="pb-4">
              <label for="advanced-search-input" class="sr-only">
                Search Terms
              </label>
              <AccessibleCombobox
                :key="searchStore.autocompleteInputResetKey"
                id-prefix="advanced-search"
                :aria-label="`${labelForSearchInput()}`"
                clearable
                :get-value="() => model.queryText"
                input-type="search"
                :items="searchStore.searchHistory"
                label="Search Terms"
                list-label="Previous Searches"
                :menu-props="{attach: '#advanced-search-container'}"
                :on-toggle-menu="isOpen => isFocusLockDisabled = isOpen"
                :on-submit="search"
                :required="searchInputRequired"
                :set-value="v => model.queryText = v"
              />
            </div>
            <div id="advanced-search-extent-help" class="font-size-16 font-weight-bold">
              What is the extent of your search?
              <span
                v-if="!model.includeAdmits && !model.includeStudents && !model.includeCourses && !model.includeNotes"
                class="text-error"
              >
                Please select one or more.
              </span>
            </div>
            <div class="align-center d-flex flex-wrap">
              <v-checkbox
                v-if="currentUser.canAccessAdmittedStudents"
                id="search-include-admits-checkbox"
                v-model="model.includeAdmits"
                aria-describedby="advanced-search-extent-help"
                class="mr-2"
                color="primary"
                hide-details
                label="Students"
              >
                <template #label>
                  Admitted students
                </template>
              </v-checkbox>
              <v-checkbox
                id="search-include-students-checkbox"
                v-model="model.includeStudents"
                aria-describedby="advanced-search-extent-help"
                class="mr-2"
                color="primary"
                hide-details
              >
                <template #label>
                  Students
                </template>
              </v-checkbox>
              <v-checkbox
                v-if="currentUser.canAccessCanvasData"
                id="search-include-courses-checkbox"
                v-model="model.includeCourses"
                aria-describedby="advanced-search-extent-help"
                class="mr-2"
                color="primary"
                hide-details
              >
                <template #label>
                  Classes
                </template>
              </v-checkbox>
              <v-checkbox
                v-if="currentUser.canAccessAdvisingData"
                id="search-include-notes-checkbox"
                v-model="model.includeNotes"
                aria-controls="search-option-note-filters"
                :aria-expanded="model.includeNotes"
                aria-describedby="advanced-search-extent-help"
                class="mr-2"
                color="primary"
                hide-details
                @change="onChangeIncludeNotes"
              >
                <template #label>
                  Notes, Appointments, and eForms
                </template>
              </v-checkbox>
            </div>
            <v-expand-transition v-if="currentUser.canAccessAdvisingData">
              <v-card
                v-show="model.includeNotes"
                id="search-option-note-filters"
                color="primary"
                min-width="21.875rem"
                variant="outlined"
              >
                <v-card-title>
                  <h2 class="notes-and-appointments-filters-header">Filters for notes, appointments, and eForms</h2>
                </v-card-title>
                <v-card-text class="w-100">
                  <div class="px-3">
                    <label class="form-control-label" for="search-option-note-filters-topic">
                      <span class="sr-only">Search Notes by Topic (notes only)</span>Topic<span class="notes-only-hint text-medium-emphasis" aria-hidden="true"> (notes only)</span>
                    </label>
                    <div>
                      <select
                        id="search-option-note-filters-topic"
                        v-model="model.topic"
                        class="ml-0 my-2 select-menu w-75"
                        autocomplete="off"
                        :class="{'w-100': $vuetify.display.xs}"
                        :disabled="searchStore.isSearching"
                      >
                        <option
                          v-for="topic in searchStore.topicOptions"
                          :id="`search-notes-by-topic-${normalizeId(topic.value)}`"
                          :key="topic.value"
                          :value="topic.value"
                        >
                          {{ topic.text }}
                        </option>
                      </select>
                    </div>
                    <div class="pt-4">
                      <div id="note-filters-posted-by-label" class="form-control-label">
                        <span class="sr-only">Search Notes Posted By (notes only)</span>Posted By<span class="notes-only-hint text-medium-emphasis" aria-hidden="true"> (notes only)</span>
                      </div>
                      <v-radio-group
                        v-model="model.postedBy"
                        aria-labelledby="note-filters-posted-by-label"
                        hide-details
                        inline
                      >
                        <v-radio
                          id="search-options-note-filters-posted-by-anyone"
                          aria-label="Search notes posted by anyone"
                          class="mr-2"
                          :disabled="searchStore.isSearching"
                          :ischecked="model.postedBy === 'anyone'"
                          label="Anyone"
                          value="anyone"
                        />
                        <v-radio
                          id="search-options-note-filters-posted-by-you"
                          aria-label="Search notes you posted"
                          class="mr-2"
                          :disabled="searchStore.isSearching"
                          :ischecked="model.postedBy === 'you'"
                          label="You"
                          value="you"
                          @change="() => model.author = null"
                        />
                        <v-radio
                          id="search-options-note-filters-posted-by-your-department"
                          aria-label="Search notes posted by your department"
                          class="mr-2"
                          :disabled="searchStore.isSearching"
                          :ischecked="model.postedBy === 'yourDepartment'"
                          label="Your Department(s)"
                          value="yourDepartment"
                        />
                      </v-radio-group>
                    </div>
                    <div class="pt-2 w-75" :class="{'w-100': $vuetify.display.xs}">
                      <label class="form-control-label" for="search-options-note-author-input">Advisor</label>
                      <AccessibleCombobox
                        id-prefix="search-options-note-author"
                        aria-label="Advisor name or S I D lookup. Expect auto suggest."
                        :clearable="!isFetchingAdvisors"
                        :clazz="{'mt-1 text-black': true}"
                        color="primary"
                        density="compact"
                        :disabled="searchStore.isSearching || model.postedBy === 'you' || model.postedBy === 'yourDepartment'"
                        :filter-results="suggestAdvisors"
                        :get-value="() => model.postedBy === 'anyone' ? get(model.author, 'label') : null"
                        is-autocomplete
                        :is-busy="isFetchingAdvisors"
                        :items="suggestedAdvisors"
                        label="Note Author Advisor"
                        list-label="Note Author Advisors List"
                        :maxlength="56"
                        :menu-props="{attach: '#search-options-note-author-container'}"
                        min-width="12rem"
                        :on-clear="onClearAdvisorSearch"
                        :on-toggle-menu="isOpen => isFocusLockDisabled = isOpen"
                        placeholder="Enter name..."
                        :set-value="author => {
                          model.postedBy = 'anyone'
                          model.author = author
                        }"
                      />
                    </div>
                    <div class="pt-3 w-75" :class="{'w-100': $vuetify.display.xs}">
                      <label class="form-control-label" for="search-options-note-student-input">
                        <span aria-hidden="true">Student (name, email or SID)</span>
                        <span class="sr-only">Student (name, email or S I D)</span>
                      </label>
                      <AccessibleCombobox
                        id-prefix="search-options-note-student"
                        aria-label="Student name, email, or S I D lookup. Expect auto suggest."
                        :clazz="{'mt-1 text-black': true, 'demo-mode-blur': currentUser.inDemoMode}"
                        :clearable="!isFetchingStudents"
                        color="primary"
                        density="compact"
                        :disabled="searchStore.isSearching"
                        :filter-results="suggestStudents"
                        :get-value="() => get(model.student, 'label')"
                        is-autocomplete
                        :is-busy="isFetchingStudents"
                        :items="suggestedStudents"
                        label="Note Students"
                        list-label="Note Student List"
                        :maxlength="56"
                        :menu-props="{
                          attach: '#search-options-note-student-container',
                          'content-class': currentUser.inDemoMode ? 'demo-mode-blur' : ''
                        }"
                        min-width="12rem"
                        :on-clear="onClearStudentSearch"
                        :on-toggle-menu="isOpen => isFocusLockDisabled = isOpen"
                        placeholder="Enter name or SID..."
                        :set-value="student => model.student = student"
                      />
                    </div>
                    <div class="pt-3">
                      <div id="search-options-date-range-label" class="form-control-label">
                        <span class="sr-only">Search Notes by </span>Date Range
                      </div>
                      <div class="d-flex flex-wrap mt-1">
                        <div class="d-flex align-center justify-end pb-2">
                          <label
                            id="search-options-from-date-label"
                            class="text-black date-range-label"
                            for="search-options-from-date-input"
                          >
                            <span aria-hidden="true">From</span>
                            <span class="sr-only">Search notes by date range: <q>begin</q> date.</span>
                            <span class="sr-only">Format: M M slash D D slash Y Y Y Y.</span>
                          </label>
                          <AccessibleDateInput
                            aria-describedby="search-options-date-range-label"
                            aria-label="Begin date"
                            container-id="advanced-search-modal"
                            :get-value="() => model.fromDate"
                            id-prefix="search-options-from-date"
                            :max-date="model.toDate || new Date()"
                            :set-value="fromDate => model.fromDate = fromDate"
                          />
                        </div>
                        <div class="d-flex align-center justify-end pb-2">
                          <label
                            id="search-options-to-date-label"
                            class="text-black date-range-label d-flex justify-center"
                            for="search-options-to-date-input"
                          >
                            <span aria-hidden="true">To</span>
                            <span class="sr-only">Search notes by date range: <q>end</q> date.</span>
                            <span class="sr-only">Format: M M slash D D slash Y Y Y Y.</span>
                          </label>
                          <AccessibleDateInput
                            aria-describedby="search-options-date-range-label"
                            aria-label="End date"
                            container-id="advanced-search-modal"
                            :get-value="() => model.toDate"
                            id-prefix="search-options-to-date"
                            :max-date="new Date()"
                            :min-date="model.fromDate"
                            :set-value="toDate => model.toDate = toDate"
                          />
                        </div>
                      </div>
                    </div>
                  </div>
                </v-card-text>
              </v-card>
            </v-expand-transition>
          </v-card-text>
          <v-card-actions class="modal-footer">
            <div class="flex-grow-1">
              <v-btn
                v-if="model.includeNotes && !isModelEmpty()"
                id="reset-advanced-search-form-btn"
                aria-label="Reset Advanced Search Form"
                :disabled="searchStore.isSearching"
                text="Reset"
                variant="text"
                @click="() => reset(true)"
              />
            </div>
            <ProgressButton
              id="advanced-search"
              :action="search"
              :disabled="isSearchDisabled"
              :in-progress="searchStore.isSearching"
              :text="searchStore.isSearching ? 'Searching...' : 'Search'"
            />
            <v-btn
              id="advanced-search-cancel"
              aria-label="Cancel Advanced Search"
              :disabled="searchStore.isSearching"
              text="Cancel"
              variant="text"
              @click="cancel"
            />
          </v-card-actions>
        </FocusLock>
      </v-card>
    </v-dialog>
  </div>
</template>
<script setup>
import FocusLock from 'vue-focus-lock'
import {computed, ref, watch} from 'vue'
import {DateTime} from 'luxon'
import {debounce, get, isDate, map, size, trim} from 'lodash'
import {mdiTune} from '@mdi/js'
import {useRouter} from 'vue-router'
import AccessibleCombobox from '@/components/util/AccessibleCombobox'
import AccessibleDateInput from '@/components/util/AccessibleDateInput'
import AdvancedSearchModalHeader from '@/components/search/AdvancedSearchModalHeader'
import ProgressButton from '@/components/util/ProgressButton'
import {addToSearchHistory, findAdvisorsByName} from '@/api/search'
import {alertScreenReader, normalizeId, putFocusNextTick, scrollToTop, toggleModalBackgroundDisabled} from '@/lib/utils'
import {findStudentsByNameSidOrEmail} from '@/api/student'
import {labelForSearchInput} from '@/lib/search'
import {useContextStore} from '@/stores/context'
import {useSearchStore} from '@/stores/search'

const getDefaultModel = () => ({
  author: undefined,
  fromDate: undefined,
  includeAdmits: undefined,
  includeCourses: undefined,
  includeNotes: undefined,
  includeStudents: undefined,
  postedBy: undefined,
  student: undefined,
  toDate: undefined,
  topic: undefined,
  queryText: ''
})

const contextStore = useContextStore()
const currentUser = contextStore.currentUser
const searchStore = useSearchStore()
const router = useRouter()

const counter = ref(0)
const isFocusAdvSearchButton = ref(false)
const isFocusLockDisabled = ref(false)
const isFetchingAdvisors = ref(false)
const isFetchingStudents = ref(false)
const suggestedAdvisors = ref([])
const suggestedStudents = ref([])

const advisorSearchText = ref('')
const studentSearchText = ref('')

const allOptionsUnchecked = computed(() => {
  const m = model.value
  return (!currentUser.canAccessAdmittedStudents || !m.includeAdmits) && !m.includeCourses && !m.includeNotes && !m.includeStudents
})
const isSearchDisabled = computed(() => {
  return (
    searchStore.isSearching || allOptionsUnchecked.value ||
    (searchInputRequired.value && !trim(model.value.queryText)) ||
    !validDateRange.value
  )
})
const model = ref(getDefaultModel())
const searchInputRequired = computed(() => {
  const m = model.value
  return !m.includeNotes || !(m.author || m.fromDate || m.toDate || m.postedBy === 'you' || m.student || m.topic)
})
const validDateRange = computed(() => {
  const m = model.value
  let isValid
  if (isDate(m.fromDate) && isDate(m.toDate) && (m.toDate < m.fromDate)) {
    isValid = false
  } else {
    isValid = (!m.fromDate || isDate(m.fromDate)) && (!m.toDate || isDate(m.toDate))
  }
  return isValid
})

watch(() => searchStore.showAdvancedSearch, show => {
  toggleModalBackgroundDisabled(show)
  if (show) {
    model.value = {
      author: searchStore.author,
      fromDate: searchStore.fromDate,
      includeAdmits: searchStore.includeAdmits,
      includeCourses: searchStore.includeCourses,
      includeNotes: searchStore.includeNotes,
      includeStudents: searchStore.includeStudents,
      postedBy: searchStore.postedBy,
      queryText: searchStore.queryText,
      student: searchStore.student,
      toDate: searchStore.toDate,
      topic: searchStore.topic
    }
    putFocusNextTick('advanced-search-close')
  } else {
    searchStore.resetAutocompleteInput()
    suggestedAdvisors.value = []
    suggestedStudents.value = []
    putFocusNextTick('search-options-panel-toggle')
  }
})

watch(() => model.value.postedBy, () => suggestedAdvisors.value = [])

const cancel = () => {
  searchStore.setShowAdvancedSearch(false)
  searchStore.resetAutocompleteInput()
  setTimeout(() => reset(false), 100)
}

const isModelEmpty = () => {
  const m = model.value
  return !(m.author || m.toDate || m.topic || m.fromDate || m.student
    || (m.queryText && m.queryText.length > 0)
    || !m.includeCourses || !m.includeNotes || !m.includeStudents)
    && m.postedBy === 'anyone'
}

const onChangeIncludeNotes = checked => {
  if (!checked) {
    model.value.author = model.value.fromDate = model.value.student = model.value.toDate = model.value.topic = null
    model.value.postedBy = 'anyone'
  }
}

const onClearAdvisorSearch = () => {
  suggestedAdvisors.value = []
  isFetchingAdvisors.value = false
}

const onClearStudentSearch = () => {
  suggestedStudents.value = []
  isFetchingStudents.value = false
}

const openAdvancedSearch = () => {
  searchStore.setShowAdvancedSearch(true, currentUser.canAccessAdvisingData)
}

const reset = force => {
  const m = model.value
  if (force || !window.location.pathname.startsWith('/search')) {
    const currentUser = useContextStore().currentUser
    m.author = null
    m.fromDate = null
    m.postedBy = 'anyone'
    m.student = null
    m.toDate = null
    m.topic = null
    m.queryText = ''
    m.includeAdmits = currentUser.canAccessAdmittedStudents
    m.includeCourses = currentUser.canAccessCanvasData
    m.includeNotes = currentUser.canAccessAdvisingData
    m.includeStudents = true
  }
}

const search = () => {
  const m = model.value
  const q = trim(m.queryText)
  if (q || !searchInputRequired.value) {
    // Transfer contents of the model object to the Pinia store.
    searchStore.setAuthor(m.author)
    searchStore.setFromDate(m.fromDate)
    searchStore.setIncludeAdmits(m.includeAdmits)
    searchStore.setIncludeCourses(m.includeCourses)
    searchStore.setIncludeNotes(m.includeNotes)
    searchStore.setIncludeStudents(m.includeStudents)
    searchStore.setPostedBy(m.postedBy)
    searchStore.setQueryText(q)
    searchStore.setStudent(m.student)
    searchStore.setToDate(m.toDate)
    searchStore.setTopic(m.topic)

    // Next, do the search.
    searchStore.setIsSearching(true)
    const query = {
      _: counter.value++,
      notes: searchStore.includeNotes,
      students: searchStore.includeStudents
    }
    if (searchStore.includeAdmits) {
      query.admits = searchStore.includeAdmits
    }
    if (searchStore.includeCourses) {
      query.courses = searchStore.includeCourses
    }
    if (q) {
      query.q = q
    }
    if (searchStore.includeNotes) {
      if (searchStore.postedBy === 'you') {
        query.advisorCsid = currentUser.csid
        // With the UID in hand, the server has no need to look it up in CalNet to find the user's BOA-authored notes.
        query.advisorUid = currentUser.uid
      } else if (searchStore.author) {
        query.advisorCsid = searchStore.author.sid
        query.advisorUid = searchStore.author.uid
      } else if (searchStore.postedBy === 'yourDepartment') {
        if (currentUser.departments && currentUser.departments.length > 0) {
          query.departmentCodes = currentUser.departments.map((department) => department.deptCode)
        }
      }
      if (searchStore.student) {
        query.studentCsid = searchStore.student.sid
      }
      if (searchStore.topic) {
        query.noteTopic = searchStore.topic
      }
      if (searchStore.fromDate) {
        query.noteDateFrom = DateTime.fromJSDate(searchStore.fromDate).toFormat('yyyy-MM-dd')
      }
      if (searchStore.toDate) {
        query.noteDateTo = DateTime.fromJSDate(searchStore.toDate).toFormat('yyyy-MM-dd')
      }
    }
    router.push({path: '/search', query: query}).then(() => {
      searchStore.setShowAdvancedSearch(false)
      searchStore.setIsSearching(false)
    })
    if (q) {
      addToSearchHistory(q).then(history => {
        searchStore.searchHistory = history
      })
    }
  } else {
    alertScreenReader('Search input is required')
    putFocusNextTick('basic-search-input')
  }
  scrollToTop()
}

const suggestAdvisors = debounce(query => {
  const q = trim(query)
  advisorSearchText.value = q
  if (size(q) > 1) {
    isFetchingAdvisors.value = true
    findAdvisorsByName(q, 20, new AbortController()).then(results => {
      suggestedAdvisors.value = map(results, result => ({title: result.label, value: result}))
      isFetchingAdvisors.value = false
    })
  } else {
    suggestedStudents.value = []
  }
}, 500)

const suggestStudents = debounce(query => {
  const q = trim(query)
  studentSearchText.value = q
  if (size(q) > 1) {
    isFetchingStudents.value = true
    findStudentsByNameSidOrEmail(q, 20, new AbortController()).then(results => {
      suggestedStudents.value = map(results, result => ({title: result.label, value: result}))
      isFetchingStudents.value = false
    })
  } else {
    suggestedStudents.value = []
  }
}, 500)

</script>

<style scoped>
.date-range-label {
  width: 3rem;
}
.form-control-label {
  color: rgb(var(--v-theme-on-surface));
  font-size: 1rem;
  font-weight: bold;
}
.notes-and-appointments-filters-header {
  color: rgb(var(--v-theme-primary));
  font-size: 1.125rem;
  font-weight: bolder;
}
.notes-only-hint {
  font-size: 0.875rem;
}
</style>
