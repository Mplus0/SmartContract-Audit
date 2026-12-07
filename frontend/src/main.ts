import { createApp } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import App from './App.vue'
import './style.css'

const router = createRouter({
  history: createWebHashHistory(),
  scrollBehavior(to, from, saved) {
    return to.path === from.path ? false : saved || { top: 0 }
  },
  routes: [
    {
      path: '/',
      component: () => import('./views/Home.vue'),
      meta: { title: 'SOLBIT', layout: 'portal' },
    },
    {
      path: '/audit',
      component: () => import('./views/Audit.vue'),
      meta: { title: '合约审计工作台' },
    },
    {
      path: '/repair',
      component: () => import('./views/Repair.vue'),
      meta: { title: 'AI 辅助修复工坊' },
    },
    {
      path: '/manual-repair',
      component: () => import('./views/Cases.vue'),
      meta: { title: '标准修复案例库' },
    },
    {
      path: '/experiments',
      component: () => import('./views/Results.vue'),
      meta: { title: '引擎评测中心' },
    },
    // 兼容旧版路由别名，确保历史书签与刷新均不 404
    {
      path: '/cases',
      redirect: (to) => ({ path: '/manual-repair', query: to.query }),
    },
    {
      path: '/results',
      redirect: (to) => ({ path: '/experiments', query: to.query }),
    },
    {
      path: '/:pathMatch(.*)*',
      redirect: '/',
    },
  ],
})

createApp(App).use(router).mount('#app')
