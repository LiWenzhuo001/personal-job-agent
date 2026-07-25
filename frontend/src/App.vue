<script setup lang="ts">
import AppTabBar from './components/AppTabBar.vue'
</script>

<template>
  <!-- tabBar 高 h-14，底部 padding 补偿防遮挡（含安全区） -->
  <div class="h-full pb-[calc(3.5rem+env(safe-area-inset-bottom))]">
    <router-view />
  </div>
  <AppTabBar />
</template>
