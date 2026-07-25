import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/chat' },
    {
      path: '/chat',
      name: 'chat',
      component: () => import('../pages/chat/chat.vue'),
      meta: { title: '个人求职 Agent' },
    },
    {
      path: '/resume',
      name: 'resume',
      component: () => import('../pages/resume/resume.vue'),
      meta: { title: '简历生成' },
    },
    { path: '/:pathMatch(.*)*', redirect: '/chat' },
  ],
})

router.afterEach((to) => {
  document.title = to.meta.title
    ? `${to.meta.title} · 个人求职 Agent`
    : '个人求职 Agent · 我的专属求职助手'
})

export default router
