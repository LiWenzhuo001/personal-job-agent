// uni-app 应用入口（Vue3 + Vite，H5 优先）
// - 页面路由由 src/pages.json 驱动，无需 vue-router
// - 使用 createSSRApp 创建支持服务端渲染的应用实例
// - 全局样式在 style.css 和 uni.scss 中

import { createSSRApp } from 'vue'
import App from './App.vue'
import './style.css'

export function createApp() {
  const app = createSSRApp(App)
  return { app }
}
