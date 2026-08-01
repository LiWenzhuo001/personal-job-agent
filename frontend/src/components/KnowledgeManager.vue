<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed } from 'vue'
import Icon from './Icon.vue'
import { uploadKB, listKB, deleteKB } from '../api/client'
import { showToast } from '../utils/toast'

interface KBFile {
  id: string
  filename: string
  filetype: string
  size: number
  chunks: number
  status?: 'pending' | 'indexing' | 'indexed' | 'failed'
  error?: string | null
  created_at: string
}

const files = ref<KBFile[]>([])
const uploading = ref(false)
const fileInput = ref<HTMLInputElement>()
const polling = ref(false)
let pollTimer: ReturnType<typeof setInterval> | null = null

const load = async () => {
  const { data } = await listKB()
  files.value = data || []
}

// 索引状态文案与样式：pending/indexing 说明还在后台跑，indexed 正常，failed 需提示
const statusMeta = (f: KBFile): { text: string; cls: string; spin?: boolean } => {
  switch (f.status) {
    case 'pending':
      return { text: '等待索引', cls: 'text-amber-500 bg-amber-50 ring-amber-200' }
    case 'indexing':
      return { text: '索引中…', cls: 'text-brand-500 bg-brand-50 ring-brand-200', spin: true }
    case 'failed':
      return { text: '索引失败', cls: 'text-rose-500 bg-rose-50 ring-rose-200' }
    default:
      return { text: '', cls: '' }
  }
}

const isBusy = (f: KBFile) => f.status === 'pending' || f.status === 'indexing'

// 上传后轮询：直到所有文件都不在 pending/indexing 才停（文件多时后台逐一索引）
const stopPolling = () => {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
  polling.value = false
}

const startPolling = () => {
  if (pollTimer) return
  polling.value = true
  pollTimer = setInterval(async () => {
    await load()
    if (!files.value.some(isBusy)) stopPolling()
  }, 1500)
}

const totalChunks = computed(() => files.value.reduce((n, f) => n + (f.chunks || 0), 0))

const onPick = () => fileInput.value?.click()

const onChange = async () => {
  const file = fileInput.value?.files?.[0]
  if (!file) return
  uploading.value = true
  try {
    await uploadKB(file)
    await load()
    startPolling()
  } catch (err: any) {
    showToast(`上传失败：${err?.message || '未知错误'}`)
  } finally {
    uploading.value = false
    // 清空 value，允许重选同一文件再次触发 change
    if (fileInput.value) fileInput.value.value = ''
  }
}

const onDelete = async (id: string) => {
  await deleteKB(id)
  await load()
}

const extOf = (name: string) => (name.split('.').pop() || '').toUpperCase().slice(0, 4)

onMounted(() => {
  load()
  // 进入页面时若有正在索引的文件，也自动接上轮询
  setTimeout(() => {
    if (files.value.some(isBusy)) startPolling()
  }, 500)
})

onUnmounted(stopPolling)
</script>

<template>
  <div class="flex flex-col h-full">
    <input
      ref="fileInput"
      type="file"
      accept=".pdf,.docx,.txt,.md"
      class="hidden"
      @change="onChange"
    />
    <div class="flex items-center justify-between mb-3">
      <p class="text-[11px] font-semibold uppercase tracking-[0.16em] text-ink-faint flex items-center gap-1.5">
        <Icon name="folder-open" :size="13" class="text-brand-500" /> 我的知识库
      </p>
      <span v-if="files.length" class="chip !text-[10px]">{{ files.length }} 份 · {{ totalChunks }} 段</span>
    </div>

    <button
      @click="onPick"
      :disabled="uploading"
      class="group relative flex flex-col items-center justify-center gap-2 py-7 rounded-2xl border-[1.5px] border-dashed border-brand-300/80 bg-brand-50/40 text-brand-600 transition-all duration-300 hover:border-brand-500 hover:bg-brand-50 hover:shadow-glow cursor-pointer disabled:opacity-60"
    >
      <span class="w-10 h-10 rounded-xl bg-white ring-1 ring-brand-100 shadow-card flex items-center justify-center transition-transform duration-300 group-hover:-translate-y-0.5">
        <Icon :name="uploading ? 'loader' : 'upload-cloud'" :size="20" />
      </span>
      <span class="text-[13px] font-medium">{{ uploading ? '解析入库中…' : '点击上传资料' }}</span>
      <span class="text-[11px] text-ink-faint">简历 / 项目经验 / 教育 / 技能证书</span>
    </button>

    <div class="mt-3 flex-1 overflow-y-auto scroll-thin space-y-1.5">
      <div
        v-for="f in files"
        :key="f.id"
        class="group flex items-center gap-2.5 rounded-xl bg-white/70 ring-1 ring-black/[0.05] px-3 py-2.5 transition-all duration-200 hover:bg-white hover:shadow-card animate-fadeIn"
      >
        <span class="shrink-0 w-9 h-9 rounded-lg bg-gradient-to-br from-brand-50 to-violet-50 ring-1 ring-brand-100/60 flex items-center justify-center text-[9px] font-bold text-brand-600 tracking-wide">
          {{ extOf(f.filename) }}
        </span>
        <div class="flex-1 min-w-0">
          <p class="text-[13px] font-medium text-ink truncate">{{ f.filename }}</p>
          <p class="text-[11px] text-ink-faint mt-0.5">
            <template v-if="statusMeta(f).text">
              <span :class="['inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 ring-1', statusMeta(f).cls]">
                <Icon v-if="statusMeta(f).spin" name="loader" :size="10" class="animate-spin" />
                {{ statusMeta(f).text }}
              </span>
            </template>
            <template v-else>{{ f.chunks }} 段</template>
            · {{ f.created_at }}
          </p>
          <p v-if="f.status === 'failed' && f.error" class="text-[10px] text-rose-500 mt-0.5 leading-snug break-words">
            {{ f.error }}
          </p>
        </div>
        <button
          @click="onDelete(f.id)"
          class="shrink-0 w-7 h-7 rounded-lg flex items-center justify-center text-ink-faint opacity-0 group-hover:opacity-100 transition-all hover:bg-rose-50 hover:text-rose-500 cursor-pointer disabled:opacity-30"
          :disabled="isBusy(f)"
          aria-label="删除"
        >
          <Icon name="trash" :size="14" />
        </button>
      </div>
      <div v-if="!files.length" class="rounded-2xl border-[1.5px] border-dashed border-black/[0.08] py-8 text-center">
        <p class="text-xs text-ink-faint leading-5">
          暂无文档<br />上传后即可开始基于个人资料的对话
        </p>
      </div>
    </div>
  </div>
</template>
