<script setup lang="ts">
import { ref } from 'vue'
import { marked } from 'marked'
import { Sparkles, Download, Loader2, X } from 'lucide-vue-next'
import { generateResume, exportResume } from '../api/client'

const form = ref({
  target_role: '',
  target_company: '',
  emphasize_skills: [] as string[],
})
const skillInput = ref('')
const markdown = ref('')
const generating = ref(false)

const addSkill = () => {
  const s = skillInput.value.trim()
  if (s && !form.value.emphasize_skills.includes(s)) form.value.emphasize_skills.push(s)
  skillInput.value = ''
}
const removeSkill = (s: string) => {
  form.value.emphasize_skills = form.value.emphasize_skills.filter((x) => x !== s)
}

const generate = async () => {
  if (!form.value.target_role) return
  generating.value = true
  try {
    const { data } = await generateResume(form.value)
    markdown.value = data.data.markdown
  } catch (err) {
    console.error(err)
    alert('简历生成失败，请检查后端服务与知识库是否已上传资料')
  } finally {
    generating.value = false
  }
}

const exportFile = async (fmt: 'docx' | 'pdf') => {
  if (!markdown.value) return
  try {
    const res = await exportResume(form.value, fmt)
    const blob = new Blob([res.data])
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `简历_${form.value.target_role}.${fmt}`
    a.click()
    URL.revokeObjectURL(url)
  } catch (err) {
    console.error(err)
    alert('导出失败，请重试')
  }
}

const rendered = () => (markdown.value ? (marked(markdown.value) as string) : '')
</script>

<template>
  <div class="max-w-6xl mx-auto p-4 grid grid-cols-1 lg:grid-cols-[340px_1fr] gap-4 h-full">
    <!-- 表单 -->
    <div class="glass-strong rounded-2xl p-5 shadow-sm flex flex-col gap-4 h-fit">
      <div class="flex items-center gap-2 text-brand-600">
        <Sparkles :size="18" />
        <h2 class="text-base font-semibold text-slate-700">简历生成</h2>
      </div>

      <div>
        <label class="text-sm text-slate-500">目标岗位 *</label>
        <input
          v-model="form.target_role"
          type="text"
          placeholder="如：高级项目经理 / 后端开发实习生"
          class="mt-1 w-full px-3 py-2.5 rounded-xl bg-white/80 border border-white/60 outline-none focus:ring-2 focus:ring-brand-400 text-sm"
        />
      </div>

      <div>
        <label class="text-sm text-slate-500">目标公司</label>
        <input
          v-model="form.target_company"
          type="text"
          placeholder="如：字节跳动 / 留空则通用"
          class="mt-1 w-full px-3 py-2.5 rounded-xl bg-white/80 border border-white/60 outline-none focus:ring-2 focus:ring-brand-400 text-sm"
        />
      </div>

      <div>
        <label class="text-sm text-slate-500">强调技能（可选）</label>
        <div class="mt-1 flex flex-wrap gap-1.5">
          <span
            v-for="s in form.emphasize_skills"
            :key="s"
            class="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-brand-50 text-brand-600 text-xs"
          >
            {{ s }}
            <button @click="removeSkill(s)" class="hover:text-brand-700 cursor-pointer">
              <X :size="12" />
            </button>
          </span>
        </div>
        <input
          v-model="skillInput"
          @keyup.enter="addSkill"
          type="text"
          placeholder="输入技能后回车添加"
          class="mt-2 w-full px-3 py-2 rounded-xl bg-white/80 border border-white/60 outline-none focus:ring-2 focus:ring-brand-400 text-sm"
        />
      </div>

      <button
        @click="generate"
        :disabled="generating || !form.target_role"
        class="mt-1 w-full py-2.5 rounded-xl bg-brand-600 hover:bg-brand-700 disabled:opacity-50 text-white text-sm font-medium shadow-md transition flex items-center justify-center gap-2 cursor-pointer"
      >
        <Loader2 v-if="generating" :size="16" class="animate-spin" />
        <Sparkles v-else :size="16" />
        {{ generating ? '生成中…' : '生成简历' }}
      </button>

      <button
        v-if="markdown"
        @click="exportFile('docx')"
        class="w-full py-2.5 rounded-xl bg-white/70 hover:bg-white border border-white/60 text-slate-600 text-sm font-medium flex items-center justify-center gap-2 transition cursor-pointer"
      >
        <Download :size="16" /> 导出 Word
      </button>
      <button
        v-if="markdown"
        @click="exportFile('pdf')"
        class="w-full py-2.5 rounded-xl bg-white/70 hover:bg-white border border-white/60 text-slate-600 text-sm font-medium flex items-center justify-center gap-2 transition cursor-pointer"
      >
        <Download :size="16" /> 导出 PDF
      </button>
    </div>

    <!-- 预览 -->
    <div class="glass-strong rounded-2xl p-6 shadow-sm overflow-y-auto scroll-thin min-h-[60vh]">
      <div v-if="!markdown" class="h-full flex flex-col items-center justify-center text-center text-slate-400">
        <Sparkles :size="28" class="animate-floaty" />
        <p class="mt-3 text-sm">填写左侧信息并点击「生成简历」，<br />我将基于你的知识库量身定制一份简历</p>
      </div>
      <div v-else class="resume-md text-slate-700" v-html="rendered()"></div>
    </div>
  </div>
</template>
