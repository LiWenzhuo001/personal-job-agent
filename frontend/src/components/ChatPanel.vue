<script setup lang="ts">
import { ref, nextTick, onMounted } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import Icon from './Icon.vue'
import { streamChat, createSession, getMessages, exportResume } from '../api/client'

const props = withDefaults(defineProps<{ role: string; suggestions?: string[] }>(), {
  suggestions: () => [],
})
const messages = ref<
  { role: string; content: string; sources?: any[]; tools?: any[]; artifact?: any }[]
>([])
const inputText = ref('')
const streaming = ref(false)
const scroll = ref<HTMLElement>()
const sessionId = ref<string>('')
let controller: any = null

const STORAGE_KEY = 'job_agent_session_id'

const scrollToBottom = async () => {
  await nextTick()
  scroll.value?.scrollTo({ top: scroll.value.scrollHeight, behavior: 'smooth' })
}

const renderMd = (text: string) => {
  // 模型有时会把整段回答包进 ```markdown 代码围栏，导致表格以纯文本显示——整包则拆封
  let body = text.trim()
  const fence = body.match(/^```(?:markdown|md)\s*\n([\s\S]*?)\n?```$/)
  if (fence) body = fence[1]

  // 逐行预处理：表格行与代码块原样放行（行内正则修补会拆断单元格里的 **粗体**、--- 分隔线等），
  // 其余行只做两件安全的事：标题补空格、冒号词加粗。
  const out: string[] = []
  let inCode = false
  for (const line of body.split('\n')) {
    if (/^\s*```/.test(line)) {
      inCode = !inCode
      out.push(line)
      continue
    }
    if (inCode || /^\s*\|/.test(line)) {
      out.push(line)
      continue
    }
    let l = line
    l = l.replace(/(#{1,6})([^\s#])/g, '$1 $2')
    l = l.replace(/([：;；。?!？!])(\s*)([一-龥]{2,10})([：:])/g, '$1\n\n**$3**$4')
    out.push(l)
  }
  const t = out.join('\n').replace(/\n{3,}/g, '\n\n')
  return DOMPurify.sanitize(marked(t) as string, { USE_PROFILES: { html: true } })
}

// 恢复上次会话；没有则新建
const ensureSession = async () => {
  const saved = uni.getStorageSync(STORAGE_KEY)
  if (saved) {
    sessionId.value = saved
    try {
      const { data } = await getMessages(saved)
      if (data?.length) {
        messages.value = data.map((m: any) => ({
          role: m.role,
          content: m.content,
          sources: m.sources || [],
        }))
        return
      }
    } catch {
      // 会话不存在则忽略，走新建
    }
  }
  const { data } = await createSession()
  sessionId.value = data.id
  uni.setStorageSync(STORAGE_KEY, data.id)
}

const send = () => {
  const text = inputText.value.trim()
  if (!text || streaming.value) return
  messages.value.push({ role: 'user', content: text })
  const ai = { role: 'assistant', content: '', sources: [], tools: [] }
  messages.value.push(ai)
  // 必须用响应式代理（messages.value[idx]）来改内容，直接改原始 ai 不会触发重渲染
  const aiIndex = messages.value.length - 1
  inputText.value = ''
  streaming.value = true
  scrollToBottom()

  const history = messages.value
    .slice(0, -2)
    .map((m) => ({ role: m.role, content: m.content }))
  controller = streamChat(
    { message: text, role: props.role, history, session_id: sessionId.value },
    {
      onSession: (id) => {
        sessionId.value = id
        uni.setStorageSync(STORAGE_KEY, id)
      },
      onSources: (s) => (messages.value[aiIndex].sources = s),
      onToken: (t) => {
        messages.value[aiIndex].content += t
        scrollToBottom()
      },
      onToolStart: (t) => {
        const m = messages.value[aiIndex]
        if (!m.tools) m.tools = []
        m.tools.push({ ...t, status: 'running' })
        scrollToBottom()
      },
      onToolEnd: (t) => {
        const m = messages.value[aiIndex]
        const step = m.tools?.find((s: any) => s.id === t.id)
        if (step) {
          step.status = t.status
          step.summary = t.summary
        }
        scrollToBottom()
      },
      onArtifact: (a) => {
        messages.value[aiIndex].artifact = a
        scrollToBottom()
      },
      onDone: () => (streaming.value = false),
      onError: (e: any) => {
        const msg = e?.message || '未知错误'
        messages.value[aiIndex].content += `\n[出错了：${msg}]`
        streaming.value = false
      },
    },
  )
}

// ---------- 成果导出 / 复制 ----------
const exporting = ref<Record<number, boolean>>({})

const downloadArrayBuffer = (buf: ArrayBuffer, filename: string, mime: string) => {
  const blob = new Blob([buf], { type: mime })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

const doExport = async (m: any, i: number, format: 'docx' | 'pdf') => {
  if (!m.artifact?.markdown || exporting.value[i]) return
  exporting.value[i] = true
  try {
    const buf = await exportResume(
      { markdown: m.artifact.markdown, target_role: m.artifact.target_role || '简历' },
      format,
    )
    const mime =
      format === 'pdf'
        ? 'application/pdf'
        : 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    downloadArrayBuffer(buf, `${m.artifact.title || '简历'}.${format}`, mime)
  } catch (e: any) {
    uni.showToast({ title: e?.message || '导出失败', icon: 'none' })
  } finally {
    exporting.value[i] = false
  }
}

const copyArtifact = (m: any) => {
  const text = m.artifact?.markdown || ''
  if (!text) return
  uni.setClipboardData({
    data: text,
    success: () => uni.showToast({ title: '已复制 Markdown', icon: 'none' }),
  })
}

const stop = () => {
  controller?.abort()
  streaming.value = false
}

// 供外部（侧栏快捷问题）触发提问
const ask = (q: string) => {
  inputText.value = q
  send()
}

defineExpose({ send: ask })

onMounted(ensureSession)
</script>

<template>
  <div class="relative flex flex-col h-full">
    <!-- ===== 消息流 ===== -->
    <div ref="scroll" class="flex-1 overflow-y-auto scroll-thin">
      <div class="max-w-3xl mx-auto px-5 sm:px-6 py-8">
        <!-- 空状态 Hero -->
        <div v-if="!messages.length" class="min-h-[62vh] flex flex-col items-center justify-center text-center animate-fadeIn">
          <div class="relative">
            <div class="absolute -inset-6 rounded-full bg-gradient-to-br from-brand-400/30 to-violet-500/30 blur-2xl animate-pulseSoft"></div>
            <div class="relative w-16 h-16 rounded-2xl bg-gradient-to-br from-brand-600 to-violet-600 flex items-center justify-center text-white shadow-glow animate-floaty">
              <Icon name="bot" :size="30" />
            </div>
          </div>
          <h2 class="mt-7 font-display text-3xl sm:text-4xl font-bold tracking-wide text-ink">
            你好，我是你的<span class="text-gradient whitespace-nowrap">求职分身</span>
          </h2>
          <p class="mt-3 text-sm leading-6 text-ink-mute max-w-md">
            上传简历、项目、教育经历与技能证书后，我可以用「项目经理」或「大学生」的视角，<br class="hidden sm:block" />
            为你解答关于自身背景的任何问题。
          </p>

          <div v-if="suggestions.length" class="mt-8 grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full max-w-xl">
            <button
              v-for="(q, i) in suggestions"
              :key="i"
              @click="ask(q)"
              class="group flex items-center gap-3 rounded-2xl bg-white/70 ring-1 ring-black/[0.06] px-4 py-3 text-left text-[13px] text-ink-soft shadow-card transition-all duration-200 hover:-translate-y-0.5 hover:shadow-pop hover:ring-brand-300 hover:text-brand-700 cursor-pointer"
            >
              <span class="shrink-0 w-6 h-6 rounded-lg bg-brand-50 text-brand-600 flex items-center justify-center transition-colors group-hover:bg-brand-600 group-hover:text-white">
                <Icon name="messages" :size="13" />
              </span>
              <span class="leading-5">{{ q }}</span>
            </button>
          </div>
        </div>

        <!-- 消息列表 -->
        <div class="space-y-6">
          <div
            v-for="(m, i) in messages"
            :key="i"
            class="flex animate-fadeIn"
            :class="m.role === 'user' ? 'justify-end' : 'justify-start'"
          >
            <!-- 用户消息：墨色气泡 -->
            <div
              v-if="m.role === 'user'"
              class="max-w-[80%] px-5 py-3 rounded-3xl rounded-br-lg bg-ink text-white text-[14px] leading-6 shadow-card"
            >
              {{ m.content }}
            </div>

            <!-- AI 消息：编辑式排版 -->
            <div v-else class="max-w-[88%] flex gap-3">
              <div class="shrink-0 mt-0.5 w-7 h-7 rounded-lg bg-gradient-to-br from-brand-600 to-violet-600 flex items-center justify-center text-white shadow-sm">
                <Icon name="bot" :size="15" />
              </div>
              <div class="min-w-0 flex-1">
                <!-- 工具调用过程 -->
                <div
                  v-if="m.tools?.length"
                  class="mb-2.5 overflow-hidden rounded-2xl ring-1 ring-black/[0.06] bg-white/75"
                >
                  <div class="flex items-center gap-2 border-b border-black/[0.05] px-3.5 py-2 text-[11px] font-semibold tracking-wide text-ink-mute">
                    <Icon name="wrench" :size="12" class="text-brand-500" />
                    调用过程 · {{ m.tools.length }}
                  </div>
                  <ul class="space-y-1.5 px-3.5 py-2.5">
                    <li
                      v-for="(t, ti) in m.tools"
                      :key="ti"
                      class="flex items-center gap-2 text-[12.5px] leading-5"
                    >
                      <span class="shrink-0 w-4 h-4 flex items-center justify-center">
                        <Icon v-if="t.status === 'running'" name="loader" :size="12" class="text-brand-500" />
                        <Icon v-else-if="t.status === 'ok'" name="check" :size="12" class="text-emerald-500" />
                        <Icon v-else name="x" :size="12" class="text-rose-500" />
                      </span>
                      <span class="text-ink-soft">{{ t.label }}</span>
                      <span v-if="t.summary" class="truncate text-ink-faint">· {{ t.summary }}</span>
                    </li>
                  </ul>
                </div>

                <template v-if="m.content">
                  <div class="chat-md text-[14px] text-ink-soft" v-html="renderMd(m.content)"></div>
                  <span v-if="streaming && i === messages.length - 1" class="stream-caret"></span>
                </template>
                <div v-else-if="!m.tools?.length" class="flex items-center gap-1.5 py-1.5">
                  <span class="thinking-dot w-1.5 h-1.5 rounded-full bg-brand-500"></span>
                  <span class="thinking-dot w-1.5 h-1.5 rounded-full bg-brand-500"></span>
                  <span class="thinking-dot w-1.5 h-1.5 rounded-full bg-brand-500"></span>
                  <span class="text-xs text-ink-faint ml-1.5 tracking-wide">正在思考</span>
                </div>

                <!-- 生成成果卡片（简历） -->
                <div
                  v-if="m.artifact"
                  class="mt-3 overflow-hidden rounded-2xl ring-1 ring-brand-200/70 bg-gradient-to-b from-white to-brand-50/50 shadow-card"
                >
                  <div class="flex flex-wrap items-center justify-between gap-2 border-b border-brand-100/80 px-4 py-2.5">
                    <div class="flex items-center gap-2 text-[13px] font-semibold text-ink">
                      <span class="w-6 h-6 rounded-lg bg-gradient-to-br from-brand-600 to-violet-600 text-white flex items-center justify-center">
                        <Icon name="file-text" :size="13" />
                      </span>
                      {{ m.artifact.title || '生成成果' }}
                      <span class="chip !py-0.5 !px-2 !text-[10px]">简历</span>
                    </div>
                    <div class="flex items-center gap-1.5">
                      <button
                        @click="doExport(m, i, 'docx')"
                        :disabled="exporting[i]"
                        class="btn-ghost !px-2.5 !py-1 text-[11px] disabled:opacity-50"
                      >
                        <Icon name="download" :size="12" /> Word
                      </button>
                      <button
                        @click="doExport(m, i, 'pdf')"
                        :disabled="exporting[i]"
                        class="btn-ghost !px-2.5 !py-1 text-[11px] disabled:opacity-50"
                      >
                        <Icon name="download" :size="12" /> PDF
                      </button>
                      <button @click="copyArtifact(m)" class="btn-ghost !px-2.5 !py-1 text-[11px]">
                        <Icon name="copy" :size="12" /> 复制
                      </button>
                    </div>
                  </div>
                  <div class="max-h-80 overflow-y-auto scroll-thin px-4 py-3">
                    <div class="resume-md text-[13px] text-ink-soft" v-html="renderMd(m.artifact.markdown)"></div>
                  </div>
                </div>

                <details v-if="m.sources?.length" class="mt-2 text-xs text-ink-faint group/src">
                  <summary class="cursor-pointer select-none flex items-center gap-1.5 w-fit rounded-full px-2.5 py-1 ring-1 ring-black/[0.06] bg-white/60 transition-colors hover:text-brand-600 hover:ring-brand-200">
                    <Icon name="chevron-down" :size="12" /> 引用来源 · {{ m.sources.length }}
                  </summary>
                  <div class="mt-2 space-y-1.5">
                    <div
                      v-for="(s, si) in m.sources"
                      :key="si"
                      class="rounded-xl bg-white/80 ring-1 ring-black/[0.05] px-3 py-2"
                    >
                      <div class="flex items-center justify-between gap-2">
                        <span class="font-medium text-ink-mute flex items-center gap-1.5">
                          <Icon name="file-text" :size="12" class="text-brand-500" />
                          {{ s.source }}<span v-if="s.page != null" class="text-ink-faint">· 第 {{ s.page + 1 }} 页</span>
                        </span>
                        <span v-if="s.score" class="shrink-0 chip !py-0.5 !px-2 !text-[10px]">{{ (s.score * 100).toFixed(0) }}%</span>
                      </div>
                      <p class="text-ink-faint mt-1 line-clamp-2 leading-5">{{ s.snippet }}</p>
                    </div>
                  </div>
                </details>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- ===== 悬浮输入舱 ===== -->
    <div class="shrink-0 px-5 sm:px-6 pb-5 pt-2">
      <div class="max-w-3xl mx-auto">
        <div
          class="flex items-end gap-2 rounded-[26px] bg-white/90 backdrop-blur-md ring-1 ring-black/[0.07] shadow-pop pl-5 pr-2 py-2 transition-all duration-200 focus-within:ring-2 focus-within:ring-brand-500/60 focus-within:shadow-glow"
        >
          <input
            v-model="inputText"
            @keyup.enter="send"
            type="text"
            placeholder="问我关于你的项目经验、技能、教育背景…"
            class="flex-1 bg-transparent outline-none text-sm text-ink placeholder:text-ink-faint py-2"
          />
          <button
            v-if="!streaming"
            @click="send"
            class="btn-primary !rounded-full w-10 h-10 !p-0 shrink-0"
            aria-label="发送"
          >
            <Icon name="send" :size="16" />
          </button>
          <button
            v-else
            @click="stop"
            class="shrink-0 w-10 h-10 rounded-full bg-ink text-white flex items-center justify-center shadow-card transition hover:bg-black active:scale-95 cursor-pointer"
            aria-label="停止"
          >
            <span class="block w-3 h-3 rounded-[3px] bg-white"></span>
          </button>
        </div>
        <p class="mt-2 text-center text-[11px] tracking-wide text-ink-faint">
          基于你的个人知识库回答 · 内容由 AI 生成，请核对关键信息
        </p>
      </div>
    </div>
  </div>
</template>
