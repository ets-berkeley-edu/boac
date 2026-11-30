<template>
  <!-- The alert region stays in the DOM while empty, so screen readers announce the warning when it appears, not just
  when they happen to land on it. -->
  <div :id="id" role="alert">
    <v-alert
      v-if="invalidTags.length"
      class="font-size-14 line-height-normal mt-2"
      density="compact"
      role="none"
      type="error"
      variant="tonal"
    >
      <div :id="`${id}-heading`" class="font-weight-bold">Remove these tags to continue:</div>
      <ul :aria-labelledby="`${id}-heading`" class="pl-5">
        <li v-for="tag in invalidTags" :key="tag.uid">
          {{ tag.name || UNKNOWN_USER_NAME }} {{ describeInvalidUserTagReason(tag.reason) }}
        </li>
      </ul>
    </v-alert>
  </div>
</template>

<script setup lang="ts">
import type {PropType} from 'vue'
import type {InvalidUserTag} from '@/lib/types'
import {UNKNOWN_USER_NAME, describeInvalidUserTagReason} from '@/lib/user-tags'

// Lists the tags the author must remove before the note or comment can be saved, each with the reason it isn't allowed.
// RichTextEditor renders it under the editor and points the editor's aria-describedby at it.
defineProps({
  id: {
    required: true,
    type: String
  },
  invalidTags: {
    required: true,
    type: Array as PropType<InvalidUserTag[]>
  }
})
</script>
