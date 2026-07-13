<script setup lang="ts">
import { useRouter } from 'vue-router'
import { ArrowLeft } from 'lucide-vue-next'
import ResumeGenerator from '../components/ResumeGenerator.vue'

const router = useRouter()
</script>

<template>
  <div class="h-full flex flex-col">
    <header
      class="fixed top-0 inset-x-0 h-14 z-30 glass-strong border-b border-white/40 flex items-center gap-3 px-4"
    >
      <button
        @click="router.push('/')"
        class="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white/70 hover:bg-white text-slate-600 text-sm transition cursor-pointer"
      >
        <ArrowLeft :size="16" /> 返回对话
      </button>
      <h1 class="text-sm font-semibold text-slate-700">简历生成</h1>
    </header>

    <div class="pt-14 flex-1 overflow-y-auto scroll-thin">
      <ResumeGenerator />
    </div>
  </div>
</template>
