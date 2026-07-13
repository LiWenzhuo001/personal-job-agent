<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { UploadCloud, FileText, Trash2, FolderOpen } from 'lucide-vue-next'
import { uploadKB, listKB, deleteKB } from '../api/client'

const files = ref<any[]>([])
const uploading = ref(false)
const fileInput = ref<HTMLInputElement>()

const load = async () => {
  const { data } = await listKB()
  files.value = data.data || []
}

const onPick = () => fileInput.value?.click()

const onUpload = async (e: Event) => {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  uploading.value = true
  try {
    await uploadKB(f)
    await load()
  } catch (err: any) {
    console.error(err)
    const detail = err?.response?.data?.detail || err?.message || '未知错误'
    alert(`上传失败：${detail}`)
  } finally {
    uploading.value = false
    ;(e.target as HTMLInputElement).value = ''
  }
}

const onDelete = async (id: string) => {
  await deleteKB(id)
  await load()
}

onMounted(load)
</script>

<template>
  <div class="flex flex-col h-full">
    <div class="flex items-center gap-2 mb-3">
      <FolderOpen :size="18" class="text-brand-600" />
      <h3 class="text-sm font-semibold text-slate-700">我的知识库</h3>
    </div>

    <button
      @click="onPick"
      :disabled="uploading"
      class="flex flex-col items-center justify-center gap-2 py-6 rounded-2xl border-2 border-dashed border-brand-300 text-brand-600 hover:bg-brand-50 transition duration-200 cursor-pointer"
    >
      <UploadCloud :size="26" :class="uploading ? 'animate-pulse' : ''" />
      <span class="text-sm font-medium">{{ uploading ? '解析入库中…' : '点击上传资料' }}</span>
      <span class="text-xs text-slate-400">简历 / 项目经验 / 教育 / 技能证书</span>
    </button>
    <input
      ref="fileInput"
      type="file"
      accept=".pdf,.docx,.txt,.md"
      class="hidden"
      @change="onUpload"
    />

    <div class="mt-3 flex-1 overflow-y-auto scroll-thin space-y-2">
      <div
        v-for="f in files"
        :key="f.id"
        class="group flex items-center gap-2 p-2 rounded-xl glass hover:shadow transition animate-fadeIn"
      >
        <FileText :size="16" class="text-brand-500 shrink-0" />
        <div class="flex-1 min-w-0">
          <p class="text-sm text-slate-700 truncate">{{ f.filename }}</p>
          <p class="text-xs text-slate-400">{{ f.chunks }} 段 · {{ f.created_at }}</p>
        </div>
        <button
          @click="onDelete(f.id)"
          class="opacity-0 group-hover:opacity-100 text-rose-500 hover:text-rose-600 transition cursor-pointer"
        >
          <Trash2 :size="15" />
        </button>
      </div>
      <p v-if="!files.length" class="text-xs text-slate-400 text-center py-6">
        暂无文档，上传后即可开始基于个人资料的对话
      </p>
    </div>
  </div>
</template>
