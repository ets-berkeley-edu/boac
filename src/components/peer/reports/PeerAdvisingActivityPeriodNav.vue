<template>
  <div class="align-center d-flex flex-column">
    <div
      :aria-label="groupLabel"
      class="align-center d-flex flex-wrap justify-center"
      role="group"
    >
      <v-btn
        :id="`${idPrefix}-previous`"
        :aria-label="`Previous ${periodName}`"
        density="comfortable"
        :disabled="!hasPrevious"
        :icon="mdiChevronLeft"
        variant="text"
        @click="emit('previous')"
      />
      <div :id="`${idPrefix}-label`" class="font-weight-bold px-2 text-center">
        {{ label }}
      </div>
      <v-btn
        :id="`${idPrefix}-next`"
        :aria-label="`Next ${periodName}`"
        density="comfortable"
        :disabled="!hasNext"
        :icon="mdiChevronRight"
        variant="text"
        @click="emit('next')"
      />
      <v-btn
        :id="`${idPrefix}-current`"
        class="ml-2"
        density="comfortable"
        :disabled="!hasNext"
        :text="`This ${periodName}`"
        variant="outlined"
        @click="emit('current')"
      />
    </div>
    <!-- The line is always there, so that the page does not move when the total arrives. -->
    <div :id="`${idPrefix}-total`" class="text-center" style="min-height: 1.5em">
      {{ total }}
    </div>
  </div>
</template>

<script setup lang="ts">
import {mdiChevronLeft, mdiChevronRight} from '@mdi/js'

defineProps({
  groupLabel: {
    required: true,
    type: String
  },
  hasNext: {
    required: true,
    type: Boolean
  },
  hasPrevious: {
    required: true,
    type: Boolean
  },
  idPrefix: {
    required: true,
    type: String
  },
  label: {
    required: true,
    type: String
  },
  periodName: {
    required: true,
    type: String
  },
  // For example, "Total: 37 notes". Blank until the period has loaded.
  total: {
    default: '',
    required: false,
    type: String
  }
})

const emit = defineEmits(['current', 'next', 'previous'])
</script>
