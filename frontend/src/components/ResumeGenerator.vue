<script setup lang="ts">
import { ref } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import Icon from './Icon.vue'
import { generateResume, exportResume } from '../api/client'
import { showToast } from '../utils/toast'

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
    markdown.value = data.markdown
  } catch (err: any) {
    showToast('简历生成失败，请检查后端与知识库')
  } finally {
    generating.value = false
  }
}

const exportFile = async (fmt: 'docx' | 'pdf') => {
  if (!markdown.value) return
  try {
    const buf = await exportResume({ markdown: markdown.value, target_role: form.value.target_role }, fmt)
    const blob = new Blob([buf], { type: fmt === 'pdf' ? 'application/pdf' : 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `简历_${form.value.target_role}.${fmt}`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  } catch (err: any) {
    showToast('导出失败，请重试')
  }
}

const rendered = () => (markdown.value ? DOMPurify.sanitize(marked(markdown.value) as string, { USE_PROFILES: { html: true } }) : '')
</script>

<template>
  <div class="max-w-6xl mx-auto p-5 sm:p-6 grid grid-cols-1 lg:grid-cols-[360px_1fr] gap-5 h-full">
    <!-- ===== 表单 ===== -->
    <div class="surface-pop p-6 flex flex-col gap-5 h-fit animate-fadeIn">
      <div>
        <p class="text-[11px] font-semibold uppercase tracking-[0.16em] text-ink-faint flex items-center gap-1.5">
          <Icon name="sparkles" :size="13" class="text-brand-500" /> 定制简历
        </p>
        <h2 class="mt-1.5 font-display text-xl font-bold text-ink">面向目标岗位，量身生成</h2>
      </div>

      <div>
        <label class="text-xs font-medium text-ink-mute">目标岗位 <span class="text-brand-600">*</span></label>
        <input
          v-model="form.target_role"
          type="text"
          placeholder="如：高级项目经理 / 后端开发实习生"
          class="field mt-1.5"
        />
      </div>

      <div>
        <label class="text-xs font-medium text-ink-mute">目标公司</label>
        <input
          v-model="form.target_company"
          type="text"
          placeholder="如：字节跳动 / 留空则通用"
          class="field mt-1.5"
        />
      </div>

      <div>
        <label class="text-xs font-medium text-ink-mute">强调技能（可选）</label>
        <div v-if="form.emphasize_skills.length" class="mt-2 flex flex-wrap gap-1.5">
          <span v-for="s in form.emphasize_skills" :key="s" class="chip">
            {{ s }}
            <button @click="removeSkill(s)" class="hover:text-brand-900 transition cursor-pointer">
              <Icon name="x" :size="11" />
            </button>
          </span>
        </div>
        <input
          v-model="skillInput"
          @keyup.enter="addSkill"
          type="text"
          placeholder="输入技能后回车添加"
          class="field mt-2"
        />
      </div>

      <button
        @click="generate"
        :disabled="generating || !form.target_role"
        class="btn-primary w-full py-3 text-sm"
      >
        <Icon v-if="generating" name="loader" :size="15" />
        <Icon v-else name="sparkles" :size="15" />
        {{ generating ? '正在撰写…' : '生成简历' }}
      </button>

      <div v-if="markdown" class="grid grid-cols-2 gap-2">
        <button @click="exportFile('docx')" class="btn-ghost py-2.5 text-[13px]">
          <Icon name="download" :size="14" /> Word
        </button>
        <button @click="exportFile('pdf')" class="btn-ghost py-2.5 text-[13px]">
          <Icon name="download" :size="14" /> PDF
        </button>
      </div>
    </div>

    <!-- ===== A4 预览 ===== -->
    <div class="min-h-[60vh] overflow-y-auto scroll-thin rounded-2xl">
      <div v-if="!markdown" class="h-full min-h-[60vh] flex flex-col items-center justify-center text-center animate-fadeIn">
        <div class="relative">
          <div class="absolute -inset-5 rounded-full bg-gradient-to-br from-brand-400/25 to-violet-500/25 blur-2xl animate-pulseSoft"></div>
          <div class="relative w-14 h-14 rounded-2xl bg-white ring-1 ring-black/[0.06] shadow-pop flex items-center justify-center text-brand-600 animate-floaty">
            <Icon name="file-text" :size="24" />
          </div>
        </div>
        <p class="mt-5 font-display text-lg font-bold text-ink">简历预览</p>
        <p class="mt-1.5 text-[13px] leading-6 text-ink-mute">
          填写左侧信息并点击「生成简历」<br />我将基于你的知识库量身定制
        </p>
      </div>
      <div v-else class="mx-auto max-w-[760px] bg-white rounded-xl ring-1 ring-black/[0.06] shadow-doc px-10 sm:px-14 py-12 animate-fadeIn">
        <div class="resume-md text-[13.5px] text-ink-soft" v-html="rendered()"></div>
      </div>
    </div>
  </div>
</template>
