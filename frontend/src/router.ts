import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from './stores/auth'
import LoginView from './views/LoginView.vue'
import InboxView from './views/InboxView.vue'
import TopicsView from './views/TopicsView.vue'
import CreateView from './views/CreateView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', component: LoginView, meta: { public: true } },
    { path: '/', redirect: '/inbox' },
    { path: '/inbox', component: InboxView },
    { path: '/topics', component: TopicsView },
    { path: '/topics/:id', component: TopicsView },
    { path: '/create', component: CreateView },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!auth.initialized) await auth.check()
  if (!to.meta.public && !auth.user) return '/login'
  if (to.path === '/login' && auth.user) return '/inbox'
})

export default router
