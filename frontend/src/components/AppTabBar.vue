<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from './Icon.vue'

const route = useRoute()
const router = useRouter()

const tabs = [
  { path: '/chat', label: '对话', icon: 'messages' },
  { path: '/resume', label: '简历', icon: 'file-text' },
]

const current = computed(() => route.path)
</script>

<template>
  <nav class="fixed bottom-0 inset-x-0 z-40 bg-white/90 backdrop-blur-md border-t border-black/[0.06] pb-[env(safe-area-inset-bottom)]">
    <div class="h-14 grid grid-cols-2 max-w-md mx-auto">
      <button
        v-for="t in tabs"
        :key="t.path"
        @click="router.push(t.path)"
        class="flex flex-col items-center justify-center gap-1 cursor-pointer transition-colors duration-200"
        :class="current.startsWith(t.path) ? 'text-brand-600' : 'text-ink-faint hover:text-ink-mute'"
      >
        <Icon :name="t.icon" :size="20" />
        <span class="text-[10px] font-medium leading-none">{{ t.label }}</span>
      </button>
    </div>
  </nav>
</template>
