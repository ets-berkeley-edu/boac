<template>
  <v-badge
    v-if="currentUser.unreadMessageCount"
    :id="`${idPrefix}-messages-count`"
    :aria-label="pluralize('new message', currentUser.unreadMessageCount)"
    class="font-size-14 font-weight-bold v-badge-override"
    color="category-alert"
    :content="currentUser.unreadMessageCount"
    inline
    max="99"
  />
</template>

<script setup lang="ts">
import {pluralize} from '@/lib/utils'
import {useContextStore} from '@/stores/context'

defineProps({
  idPrefix: {
    required: true,
    type: String
  }
})
const contextStore = useContextStore()
const currentUser = contextStore.currentUser
</script>
