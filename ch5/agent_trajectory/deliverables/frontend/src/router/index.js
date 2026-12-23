import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    name: 'trajectory-workspace',
    meta: { title: 'Agent Trajectory Visualizer' },
    component: () => import('@/views/TrajectoryWorkspaceView.vue'),
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    redirect: '/',
  },
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
})

router.afterEach((to) => {
  if (typeof document !== 'undefined') {
    document.title = to.meta?.title || 'Agent Trajectory Visualizer'
  }
})

export default router
