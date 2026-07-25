<script setup lang="ts">
import { useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import ResumeGenerator from '../../components/ResumeGenerator.vue'

const router = useRouter()
const goChat = () => router.push('/chat')
</script>

<template>
  <div class="h-full flex flex-col">
    <header class="fixed top-0 inset-x-0 h-16 z-30 bg-paper/80 backdrop-blur-xl border-b border-black/[0.06] flex items-center justify-between gap-3 px-4 sm:px-6">
      <div class="flex items-center gap-3">
        <button @click="goChat" class="btn-ghost px-3.5 py-2 text-[13px]">
          <Icon name="arrow-left" :size="14" /> 返回对话
        </button>
        <div class="hidden sm:block h-5 w-px bg-black/[0.08]"></div>
        <h1 class="hidden sm:block font-display text-[15px] font-bold tracking-wide text-ink">简历生成</h1>
      </div>
      <div class="flex items-center gap-3">
        <div class="shrink-0 w-8 h-8 rounded-lg bg-gradient-to-br from-brand-600 to-violet-600 flex items-center justify-center text-white shadow-glow">
          <Icon name="sparkles" :size="15" />
        </div>
      </div>
    </header>

    <div class="pt-16 flex-1 overflow-y-auto scroll-thin">
      <ResumeGenerator />
    </div>
  </div>
</template>
