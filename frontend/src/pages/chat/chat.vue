<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import RoleSwitcher from '../../components/RoleSwitcher.vue'
import KnowledgeManager from '../../components/KnowledgeManager.vue'
import ChatPanel from '../../components/ChatPanel.vue'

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

const goResume = () => router.push('/resume')
</script>

<template>
  <div class="h-full flex flex-col">
    <!-- ===== 顶栏 ===== -->
    <header class="fixed top-0 inset-x-0 h-16 z-30 bg-paper/80 backdrop-blur-xl border-b border-black/[0.06] flex items-center justify-between gap-3 px-4 sm:px-6">
      <div class="flex items-center gap-3 min-w-0">
        <div class="shrink-0 w-9 h-9 rounded-xl bg-gradient-to-br from-brand-600 to-violet-600 flex items-center justify-center text-white shadow-glow">
          <Icon name="sparkles" :size="17" />
        </div>
        <div class="min-w-0">
          <p class="font-display text-[15px] font-bold tracking-wide text-ink leading-tight truncate">求职分身</p>
          <p class="text-[10px] uppercase tracking-[0.18em] text-ink-faint leading-tight">Personal Job Agent</p>
        </div>
      </div>

      <div class="hidden sm:block">
        <RoleSwitcher v-model="role" />
      </div>

      <div class="flex items-center gap-2">
        <button
          @click="showKB = !showKB"
          class="lg:hidden btn-ghost w-9 h-9 !p-0 !rounded-xl"
          aria-label="知识库"
        >
          <Icon name="file-text" :size="16" />
        </button>
        <button @click="goResume" class="btn-primary px-4 py-2 text-[13px]">
          <Icon name="file-text" :size="14" />
          <span class="hidden sm:inline">生成简历</span>
          <span class="sm:hidden">简历</span>
        </button>
      </div>
    </header>

    <!-- ===== 主体三栏 ===== -->
    <div class="pt-16 flex-1 flex min-h-0">
      <!-- 左栏 -->
      <aside class="hidden lg:flex w-60 shrink-0 flex-col gap-4 p-5 border-r border-black/[0.06]">
        <div>
          <p class="text-[11px] font-semibold uppercase tracking-[0.16em] text-ink-faint mb-2.5 flex items-center gap-1.5">
            <Icon name="lightbulb" :size="13" class="text-brand-500" /> 使用提示
          </p>
          <div class="surface p-4">
            <p class="text-xs leading-5 text-ink-mute">
              切换上方「项目经理 / 大学生」视角，我会以不同口吻介绍你自己。先到右侧上传简历、项目、教育与证书资料。
            </p>
          </div>
        </div>

        <div class="flex-1 min-h-0 flex flex-col">
          <p class="text-[11px] font-semibold uppercase tracking-[0.16em] text-ink-faint mb-2.5 flex items-center gap-1.5">
            <Icon name="messages" :size="13" class="text-brand-500" /> 快速提问
          </p>
          <div class="space-y-1.5 overflow-y-auto scroll-thin">
            <button
              v-for="(q, i) in suggestions"
              :key="i"
              @click="ask(q)"
              class="group w-full flex items-start gap-2.5 rounded-xl px-3 py-2.5 text-left text-[13px] leading-5 text-ink-mute transition-all duration-200 hover:bg-white hover:text-brand-700 hover:shadow-card hover:ring-1 hover:ring-black/[0.06] cursor-pointer"
            >
              <span class="shrink-0 mt-0.5 font-display text-xs font-bold text-brand-400 group-hover:text-brand-600">{{ String(i + 1).padStart(2, '0') }}</span>
              {{ q }}
            </button>
          </div>
        </div>
      </aside>

      <!-- 中间对话 -->
      <main class="flex-1 min-w-0">
        <ChatPanel ref="chatRef" :role="role" :suggestions="suggestions" />
      </main>

      <!-- 右侧知识库 -->
      <aside
        :class="[
          'shrink-0 w-80 p-5 border-l border-black/[0.06] bg-paper/60',
          showKB ? 'fixed inset-y-0 right-0 z-40 pt-20 lg:static lg:pt-5' : 'hidden lg:block',
        ]"
      >
        <KnowledgeManager />
      </aside>
    </div>
  </div>
</template>
