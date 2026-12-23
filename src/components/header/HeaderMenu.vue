<template>
  <div class="d-flex justify-space-around" role="navigation">
    <v-menu
      eager
      transition="slide-y-transition"
      variant="link"
      max-width="calc(100vw - 32px)"
      :width="isPeerAdvisorManager(currentUser) ? '20rem' : '13.75rem'"
      @update:model-value="isOpen => isMenuOpen = isOpen"
    >
      <template #activator="{ props }">
        <button
          id="header-dropdown-under-name"
          class="v-btn button-menu header-button-menu bg-primary px-1 px-sm-3 text-body-1 text-white"
          :class="{'button-menu-active': isMenuOpen}"
          v-bind="props"
          @mousedown="onSafariActivatorMousedown"
        >
          {{ currentUser.firstName || `UID:${currentUser.uid}` }}
          <v-icon :icon="mdiMenuDown" size="1.5rem" />
          <span class="sr-only"> quick links</span>
          <NewMessageCount id-prefix="header-button" />
        </button>
      </template>
      <v-list aria-labelledby="header-dropdown-under-name" density="compact">
        <v-list-item v-if="currentUser.canReadDegreeProgress" class="pa-0">
          <v-btn
            id="header-menu-degree-check"
            :aria-current="route.path === '/degrees' ? 'page' : false"
            block
            class="header-menu-item"
            color="primary"
            density="comfortable"
            size="large"
            text="Degree Checks"
            to="/degrees"
            variant="text"
          />
        </v-list-item>
        <v-list-item
          v-for="peerAdvisingDepartment in peerAdvisingDepartments"
          :key="peerAdvisingDepartment.peerAdvisingDepartmentId"
          class="pa-0"
        >
          <v-btn
            v-if="peerAdvisingDepartments.length === 1"
            id="header-menu-peer-management"
            :aria-current="route.path.startsWith('/peer/management') ? 'page' : false"
            block
            class="header-menu-item"
            color="primary"
            density="comfortable"
            size="large"
            text="Peer Advising Manager Dashboard"
            :to="`/peer/management/${peerAdvisingDepartment.peerAdvisingDepartmentId}`"
            variant="text"
          />
          <v-btn
            v-if="peerAdvisingDepartments.length > 1"
            :id="`header-menu-peer-management-${peerAdvisingDepartment.peerAdvisingDepartmentId}`"
            :aria-current="route.path.startsWith(`/peer/management/${peerAdvisingDepartment.peerAdvisingDepartmentId}`) ? 'page' : false"
            block
            class="header-menu-item"
            color="primary"
            density="comfortable"
            size="large"
            :text="`Peer Advising Dashboard: ${peerAdvisingDepartment.name}`"
            :to="`/peer/management/${peerAdvisingDepartment.peerAdvisingDepartmentId}`"
            variant="text"
          />
        </v-list-item>
        <v-list-item v-if="currentUser.isAdmin || myDirectorDepartment" class="pa-0">
          <v-btn
            id="header-menu-analytics"
            :aria-current="route.path.startsWith('/analytics') ? 'page' : false"
            block
            class="header-menu-item"
            color="primary"
            density="comfortable"
            size="large"
            text="Flight Data Recorder"
            :to="currentUser.isAdmin ? '/analytics/qcadv' : `/analytics/${myDirectorDepartment.toLowerCase()}`"
            variant="text"
          />
        </v-list-item>
        <v-list-item v-if="currentUser.isAdmin" class="pa-0">
          <v-btn
            id="header-menu-flight-deck"
            :aria-current="route.path === '/admin' ? 'page' : false"
            block
            class="header-menu-item"
            color="primary"
            density="comfortable"
            size="large"
            text="Flight Deck"
            to="/admin"
            variant="text"
          />
        </v-list-item>
        <v-list-item v-if="currentUser.isAdmin" class="pa-0">
          <v-btn
            id="header-menu-passengers"
            :aria-current="route.path === '/admin/passengers' ? 'page' : false"
            block
            class="header-menu-item"
            color="primary"
            density="comfortable"
            size="large"
            text="Passenger Manifest"
            to="/admin/passengers"
            variant="text"
          />
        </v-list-item>
        <v-list-item v-if="!currentUser.isAdmin" class="pa-0">
          <v-btn
            id="header-menu-profile"
            :aria-current="route.path === (isPeerAdvisor(currentUser) ? '/peer_advisor/profile' : '/profile') ? 'page' : false"
            block
            class="header-menu-item"
            color="primary"
            density="comfortable"
            size="large"
            text="Profile"
            to="/profile"
            variant="text"
          />
        </v-list-item>
        <v-list-item class="pa-0" density="compact">
          <v-btn
            id="header-menu-messages"
            :aria-current="route.path === (isPeerAdvisor(currentUser) ? '/peer_advisor/messages' : '/messages') ? 'page' : false"
            block
            class="header-menu-item"
            color="primary"
            density="comfortable"
            size="large"
            text="Messages"
            to="/messages"
            variant="text"
          >
            <template #append>
              <NewMessageCount class="ml-2" id-prefix="header-menu" />
            </template>
          </v-btn>
        </v-list-item>
        <v-list-item class="pa-0">
          <v-btn
            block
            class="header-menu-item font-size-16 font-weight-500 justify-start text-decoration-none w-100"
            color="primary"
            density="comfortable"
            :href="`mailto:${contextStore.config.supportEmailAddress}`"
            size="large"
            target="_blank"
            variant="text"
          >
            Feedback/Help<span class="sr-only">: Email the BOA team (opens in new tab)</span>
          </v-btn>
        </v-list-item>
        <v-list-item class="pa-0">
          <v-btn
            id="header-menu-log-out"
            block
            class="header-menu-item"
            color="primary"
            density="comfortable"
            size="large"
            text="Log Out"
            variant="text"
            @click="logOut"
          />
        </v-list-item>
      </v-list>
    </v-menu>
  </div>
</template>

<script setup>
import {mdiMenuDown} from '@mdi/js'
import {onMounted, ref} from 'vue'
import {useRoute} from 'vue-router'
import NewMessageCount from '@/components/header/NewMessageCount'
import {alertScreenReader} from '@/lib/utils'
import {onSafariActivatorMousedown} from '@/lib/menu-focus'
import {getCasLogoutUrl} from '@/api/auth'
import {isPeerAdvisor, isPeerAdvisorManager} from '@/lib/boa-user'
import {getPeerAdvisorDepartmentMemberships, myDeptCodes} from '@/lib/berkeley-department'
import {useContextStore} from '@/stores/context'

const contextStore = useContextStore()
const currentUser = contextStore.currentUser
const deptCodes = myDeptCodes(['director'])
const isMenuOpen = ref(false)
const myDirectorDepartment = deptCodes && deptCodes[0]
const peerAdvisingDepartments = ref()
const route = useRoute()

onMounted(() => {
  peerAdvisingDepartments.value = getPeerAdvisorDepartmentMemberships(currentUser, 'peer_advisor_manager')
})

const logOut = () => {
  alertScreenReader('BOA: signing out.')
  getCasLogoutUrl().then(data => window.location.href = data.casLogoutUrl)
}
</script>

<style lang="scss" scoped>
.header-button-menu {
  height: 2.875rem;
  &::after {
    outline-style: solid;
    outline-width: 0.125rem;
  }
}
.header-menu-item {
  border-radius: 0;
  font-size: 1rem;
  height: auto !important;
  letter-spacing: normal;
  justify-content: start;
  min-height: var(--v-btn-height);
  text-decoration-line: none;
  :deep(.v-btn__content) {
    overflow-wrap: anywhere;
    text-align: start;
    white-space: normal;
  }
}
</style>
