import Highcharts from 'highcharts/highcharts'
import 'highcharts/highcharts-more'
import 'highcharts/modules/heatmap'
import 'highcharts/modules/sonification'
import 'highcharts/modules/accessibility'
import axios from 'axios'
import {CkeditorPlugin} from '@ckeditor/ckeditor5-vue'
import VueHighcharts from 'vue-highcharts'
import {createApp} from 'vue'
import {createPinia} from 'pinia'
import {trim} from 'lodash'
import {setupCalendar} from 'v-calendar'
import linkifyHtml from 'linkify-html'
import App from './App.vue'
import {getServiceAnnouncement} from '@/api/config'
import {appErrorHandler, initializeAxios} from '@/lib/axios-utils'
import {useContextStore} from '@/stores/context'
import vuetify from '@/plugins/vuetify'
import router from '@/router'
import axiosPlugin from '@/plugins/axios'
import {initGoogleAnalytics} from '@/lib/ga'
import {tableCaption} from '@/directives/tableCaption'

const apiBaseUrl: string = import.meta.env.VITE_APP_API_BASE_URL
const isVueAppDebugMode: boolean = trim(import.meta.env.VITE_APP_DEBUG).toLowerCase() === 'true'

const app = createApp(App)
app.config.errorHandler = appErrorHandler
app.use(axiosPlugin, {baseUrl: apiBaseUrl})
  .use(CkeditorPlugin)
  .use(createPinia())
  .use(setupCalendar, {})
  .use(VueHighcharts, {Highcharts})
  .use(vuetify)
  .directive('accessibleGrade', {
    beforeMount: (el, binding) => el.innerHTML = binding.value && binding.value.replace('-', '&minus;').replace('+', '&plus;'),
    unmounted: el => el.innerHTML = ''
  })
  .directive('linkified', {
    // See https://github.com/Hypercontext/linkifyjs?tab=readme-ov-file#installation-and-usage
    beforeMount: el => el.innerHTML = linkifyHtml(el.innerHTML, {defaultProtocol: 'https', target: '_blank'})
  })
  .directive('tableCaption', tableCaption)

initializeAxios(axios)

axios.get(`${apiBaseUrl}/api/config`).then(response => {
  const contextStore = useContextStore()
  contextStore.setConfig({...response.data, apiBaseUrl, isVueAppDebugMode})
  axios.get(`${apiBaseUrl}/api/profile/my`).then(response => {
    contextStore.setCurrentUser(response.data).then(() => {
      initGoogleAnalytics()
      // Async API calls, whenever possible.
      getServiceAnnouncement().then(data => {
        contextStore.setServiceAnnouncement(data)
        const pingFrequency: number = contextStore.config.pingFrequency
        if (pingFrequency) {
          // Keep session-cookie alive during user inactivity.
          setInterval(() => {
            axios.get(`${apiBaseUrl}/api/user/session_keep_alive`).then(response => {
              if (!response.data.isAuthenticated) {
                contextStore.broadcast('user-session-expired')
              }
            })
          }, pingFrequency)
        }
        app.use(router).mount('#app')
      })
    })
  })
})
