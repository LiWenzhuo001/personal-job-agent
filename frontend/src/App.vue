<script setup lang="ts">
// uni-app 不需要 <router-view/>，页面由 pages.json 驱动，框架自动挂载。
// 这里只放 App 级生命周期与全局样式（全局样式在 style.css 中）。
import { onLaunch } from '@dcloudio/uni-app'

onLaunch(() => {
  console.log('个人求职 Agent 启动')
})
</script>

<template>
  <div id="app-root">
    <slot />
  </div>
</template>

<style>
/* uni-app 页面挂载点高度铺满，使 h-full / 100vh 布局生效 */
html,
body,
#app,
#app-root,
uni-page-body {
  height: 100%;
  margin: 0;
}
</style>
