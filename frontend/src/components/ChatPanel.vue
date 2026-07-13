<script setup lang="ts">
import { ref, nextTick } from 'vue'
import { Send, User, Bot, ChevronDown } from 'lucide-vue-next'
import { marked } from 'marked'
import { streamChat } from '../api/client'

const props = defineProps<{ role: string }>()
const messages = ref<{ role: string; content: string; sources?: any[] }[]>([])
const input = ref('')
const streaming = ref(false)
const scroll = ref<HTMLElement>()
let controller: any = null

const scrollToBottom = async () => {
  await nextTick()
  scroll.value?.scrollTo({ top: scroll.value.scrollHeight, behavior: 'smooth' })
}

const renderMd = (text: string) => {
  let t = text

  // ===== 0) 关键修复：# 后面没空格时补空格 =====
  // 模型常输出 "#你好" 而非 "# 你好"，marked 不认，必须补空格
  t = t.replace(/(#{1,6})([^\s#])/g, '$1 $2')

  // ===== 1) Markdown 语法兜底 =====
  // 标题前补换行
  t = t.replace(/([^\n])\s*(#{1,6}\s)/g, '$1\n\n$2')
  // 列表项前补换行
  t = t.replace(/([^\n])\s*([-*]\s)/g, '$1\n$2')
  t = t.replace(/([^\n])\s*(\d+\.\s)/g, '$1\n$2')

  // ===== 2) 模型常见"挤一行"写法的强修复 =====
  // 场景：`## 标题·小标题A：内容…小标题B：内容…`
  // 处理：中文标点后接 2~10 个汉字的"小标题 + 冒号"时，强制换行
  t = t.replace(/([：;；。?!？!])(\s*)([\u4e00-\u9fa5]{2,10})([：:])/g, '$1\n\n**$3**$4')

  // 场景：句中 `·`（中点）分隔的短语，换行
  // 仅当 · 前后都是中文且前面已经换行或开头时，处理为加粗短语；这里保守一点不做强改

  // ===== 3) 多个连续空行压缩 =====
  t = t.replace(/\n{3,}/g, '\n\n')

  return marked(t) as string
}

const send = () => {
  const text = input.value.trim()
  if (!text || streaming.value) return
  messages.value.push({ role: 'user', content: text })
  const ai = { role: 'assistant', content: '', sources: [] }
  messages.value.push(ai)
  input.value = ''
  streaming.value = true
  scrollToBottom()

  const history = messages.value
    .slice(0, -2)
    .map((m) => ({ role: m.role, content: m.content }))
  controller = streamChat(
    { message: text, role: props.role, history },
    {
      onSources: (s) => (ai.sources = s),
      onToken: (t) => {
        ai.content += t
        scrollToBottom()
      },
      onDone: () => (streaming.value = false),
      onError: (e: any) => {
        const msg = e?.message || '未知错误'
        ai.content += `\n[出错了：${msg}]`
        streaming.value = false
      },
    },
  )
}

const stop = () => {
  controller?.abort()
  streaming.value = false
}

// 供外部（侧栏快捷问题）触发提问
const ask = (q: string) => {
  input.value = q
  send()
}

defineExpose({ send: ask })
</script>

<template>
  <div class="flex flex-col h-full">
    <div ref="scroll" class="flex-1 overflow-y-auto scroll-thin px-4 py-6 space-y-4">
      <div v-if="!messages.length" class="h-full flex flex-col items-center justify-center text-center animate-fadeIn">
        <div class="w-16 h-16 rounded-2xl bg-gradient-to-br from-brand-500 to-brand-700 flex items-center justify-center text-white shadow-xl animate-floaty">
          <Bot :size="30" />
        </div>
        <h2 class="mt-4 text-lg font-semibold text-slate-700">你好，我是你的求职分身</h2>
        <p class="mt-1 text-sm text-slate-400 max-w-md">
          上传简历、项目、教育经历与技能证书后，我可以用「项目经理」或「大学生」的视角，为你解答关于自身背景的任何问题。
        </p>
      </div>

      <div
        v-for="(m, i) in messages"
        :key="i"
        class="flex animate-fadeIn"
        :class="m.role === 'user' ? 'justify-end' : 'justify-start'"
      >
        <div
          v-if="m.role === 'user'"
          class="max-w-[78%] px-4 py-2.5 rounded-2xl rounded-br-sm bg-brand-600 text-white shadow-md"
        >
          {{ m.content }}
        </div>
        <div v-else class="max-w-[82%]">
          <template v-if="m.content">
            <div
              class="px-4 py-2.5 rounded-2xl rounded-bl-sm glass-strong shadow-sm text-slate-700 leading-relaxed chat-md"
              v-html="renderMd(m.content)"
            ></div>
          </template>
          <div v-else class="px-4 py-2.5 rounded-2xl rounded-bl-sm glass-strong shadow-sm text-slate-500">
            思考中…
          </div>
          <details v-if="m.sources?.length" class="mt-1.5 ml-1 text-xs text-slate-400">
            <summary class="cursor-pointer select-none hover:text-brand-600 flex items-center gap-1 w-fit">
              <ChevronDown :size="13" /> 引用来源（{{ m.sources.length }}）
            </summary>
            <div class="mt-1.5 space-y-1">
              <div
                v-for="(s, si) in m.sources"
                :key="si"
                class="px-2.5 py-1.5 rounded-lg bg-white/60 border border-white/60"
              >
                <span class="font-medium text-slate-500">📄 {{ s.source }}</span>
                <p class="text-slate-400 mt-0.5 line-clamp-2">{{ s.snippet }}</p>
              </div>
            </div>
          </details>
        </div>
      </div>
    </div>

    <div class="p-4 border-t border-white/40 glass">
      <div class="flex items-end gap-2 max-w-4xl mx-auto">
        <input
          v-model="input"
          @keyup.enter="send"
          type="text"
          placeholder="问我关于你的项目经验、技能、教育背景…"
          class="flex-1 px-4 py-3 rounded-2xl bg-white/80 border border-white/60 outline-none focus:ring-2 focus:ring-brand-400 text-sm text-slate-700"
        />
        <button
          v-if="!streaming"
          @click="send"
          class="w-12 h-12 rounded-2xl bg-brand-600 hover:bg-brand-700 text-white flex items-center justify-center shadow-md transition cursor-pointer"
        >
          <Send :size="18" />
        </button>
        <button
          v-else
          @click="stop"
          class="w-12 h-12 rounded-2xl bg-rose-500 hover:bg-rose-600 text-white flex items-center justify-center shadow-md transition cursor-pointer"
        >
          <span class="text-xs font-semibold">停止</span>
        </button>
      </div>
    </div>
  </div>
</template>
