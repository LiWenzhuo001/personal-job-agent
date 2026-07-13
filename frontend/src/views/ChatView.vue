<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Sparkles, FileText, MessagesSquare, Lightbulb } from 'lucide-vue-next'
import RoleSwitcher from '../components/RoleSwitcher.vue'
import KnowledgeManager from '../components/KnowledgeManager.vue'
import ChatPanel from '../components/ChatPanel.vue'

const router = useRouter()
const role = ref('project_manager')
const showKB = ref(false)
const chatRef = ref<InstanceType<typeof ChatPanel>>()

const suggestions = [
  '请介绍你最引以为傲的一个项目',
  '你的核心技能有哪些？',
  '为什么你适合项目经理这个岗位？',
  '你的教育背景与实习经历是怎样的？',
]
const ask = (q: string) => chatRef.value?.send(q)
</script>

<template>
  <div class="h-full flex flex-col">
    <!-- 顶部导航 -->
    <header
      class="fixed top-0 inset-x-0 h-14 z-30 glass-strong border-b border-white/40 flex items-center justify-between px-4"
    >
      <div class="flex items-center gap-2">
        <div
          class="w-9 h-9 rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 flex items-center justify-center text-white shadow-lg animate-floaty"
        >
          <Sparkles :size="18" />
        </div>
        <div>
          <p class="text-sm font-semibold text-slate-800 leading-tight">个人求职 Agent</p>
          <p class="text-xs text-slate-400 leading-tight">我的专属求职助手</p>
        </div>
      </div>

      <RoleSwitcher v-model="role" />

      <div class="flex items-center gap-2">
        <button
          @click="showKB = !showKB"
          class="lg:hidden w-9 h-9 rounded-xl glass flex items-center justify-center text-brand-600 cursor-pointer"
        >
          <FileText :size="18" />
        </button>
        <button
          @click="router.push('/resume')"
          class="px-4 py-2 rounded-xl bg-brand-600 hover:bg-brand-700 text-white text-sm font-medium shadow transition cursor-pointer"
        >
          简历生成
        </button>
      </div>
    </header>

    <!-- 主体三栏 -->
    <div class="pt-14 flex-1 flex min-h-0">
      <!-- 左侧导航 / 角色说明 -->
      <aside class="hidden lg:flex w-56 shrink-0 flex-col gap-3 p-4 border-r border-white/40">
        <div class="rounded-2xl glass p-4">
          <div class="flex items-center gap-2 text-brand-600 mb-2">
            <Lightbulb :size="16" />
            <span class="text-sm font-semibold text-slate-700">使用提示</span>
          </div>
          <p class="text-xs text-slate-500 leading-relaxed">
            切换上方「项目经理 / 大学生」视角，我会以不同口吻介绍你自己。先到右侧上传简历、项目、教育与证书资料。
          </p>
        </div>
        <div class="rounded-2xl glass p-4 flex-1">
          <div class="flex items-center gap-2 text-brand-600 mb-2">
            <MessagesSquare :size="16" />
            <span class="text-sm font-semibold text-slate-700">试试这样问</span>
          </div>
          <div class="space-y-2">
            <button
              v-for="(q, i) in suggestions"
              :key="i"
              @click="ask(q)"
              class="w-full text-left text-xs text-slate-600 px-3 py-2 rounded-xl bg-white/60 hover:bg-brand-50 hover:text-brand-700 transition cursor-pointer"
            >
              {{ q }}
            </button>
          </div>
        </div>
      </aside>

      <!-- 中间对话 -->
      <main class="flex-1 min-w-0">
        <ChatPanel ref="chatRef" :role="role" />
      </main>

      <!-- 右侧知识库 -->
      <aside
        :class="[
          'shrink-0 w-80 p-4 border-l border-white/40 glass',
          showKB ? 'fixed inset-y-0 right-0 z-40 lg:static' : 'hidden lg:block',
        ]"
      >
        <KnowledgeManager />
      </aside>
    </div>
  </div>
</template>
