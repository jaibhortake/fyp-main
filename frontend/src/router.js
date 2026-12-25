import { createRouter, createWebHistory } from 'vue-router'
import store from './store'

const routes = [
  { path: '/login', name: 'Login', component: () => import('./views/Login.vue'), meta: { public: true } },
  { path: '/', name: 'Dashboard', component: () => import('./views/Dashboard.vue') },
  { path: '/flight/:id', name: 'FlightDetail', component: () => import('./views/FlightDetail.vue') },
  { path: '/analytics', name: 'Analytics', component: () => import('./views/Analytics.vue') },
  { path: '/battery', name: 'Battery', component: () => import('./views/BatteryHealth.vue') },

  { path: '/:pathMatch(.*)*', redirect: '/' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// Auth guard: every route except those marked `meta.public` needs a token.
router.beforeEach(async (to) => {
  const authed = store.getters['auth/isAuthenticated']
  if (!to.meta.public && !authed) return { name: 'Login' }
  if (to.name === 'Login' && authed) return { name: 'Dashboard' }
  if (authed && !store.state.auth.user) {
    // Validates the stored token; on failure fetchMe logs out (clears the token).
    await store.dispatch('auth/fetchMe')
    if (!store.getters['auth/isAuthenticated'] && !to.meta.public) return { name: 'Login' }
  }
})

export default router
