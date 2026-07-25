// uni-app 适配的 API 客户端
// - 普通请求 / 文件上传用 uni.request / uni.uploadFile
// - 流式对话在 H5（浏览器）下直接用 fetch + ReadableStream 解析 SSE
// 所有请求走相对路径 /api，由 vite dev proxy 或 nginx 转发到后端。

const BASE = '/api'

interface UniResponse<T = any> {
  code: number
  data: T
  message?: string
}

function request<T = any>(
  url: string,
  method: 'GET' | 'POST' | 'DELETE' | 'PUT' = 'GET',
  data?: any,
): Promise<UniResponse<T>> {
  return new Promise((resolve, reject) => {
    uni.request({
      url: BASE + url,
      method,
      data,
      header: { 'Content-Type': 'application/json' },
      success: (res) => {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data as UniResponse<T>)
        } else {
          const detail =
            (res.data as any)?.detail || `HTTP ${res.statusCode}`
          reject(new Error(detail))
        }
      },
      fail: (err) => reject(new Error(err.errMsg || '网络错误')),
    })
  })
}

// ---------- 知识库 ----------
export interface KBFileInfo {
  id: string
  filename: string
  filetype: string
  size: number
  chunks: number
  created_at: string
}

export const uploadKB = (filePath: string) =>
  new Promise<UniResponse<KBFileInfo>>((resolve, reject) => {
    uni.uploadFile({
      url: BASE + '/kb/upload',
      filePath,
      name: 'file',
      success: (res) => {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(JSON.parse(res.data))
        } else {
          let detail = `HTTP ${res.statusCode}`
          try {
            detail = JSON.parse(res.data).detail || detail
          } catch {}
          reject(new Error(detail))
        }
      },
      fail: (err) => reject(new Error(err.errMsg || '上传失败')),
    })
  })

export const listKB = () => request<KBFileInfo[]>('/kb/files')
export const deleteKB = (id: string) => request(`/kb/files/${id}`, 'DELETE')

// ---------- 简历 ----------
export interface ResumeData {
  markdown: string
}

export const generateResume = (payload: any) =>
  request<ResumeData>('/resume/generate', 'POST', payload)

export const exportResume = (payload: { markdown: string; target_role?: string }, format: string) =>
  new Promise<ArrayBuffer>((resolve, reject) => {
    uni.request({
      url: `${BASE}/resume/export?format=${format}`,
      method: 'POST',
      data: payload,
      responseType: 'arraybuffer',
      header: { 'Content-Type': 'application/json' },
      success: (res) => {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data as ArrayBuffer)
        } else {
          reject(new Error(`HTTP ${res.statusCode}`))
        }
      },
      fail: (err) => reject(new Error(err.errMsg || '导出失败')),
    })
  })

// ---------- 会话 ----------
export const createSession = () => request('/chat/sessions', 'POST')
export const listSessions = () => request<{ id: string; title: string; role: string; updated_at: string }[]>('/chat/sessions')
export const getMessages = (sessionId: string) =>
  request<{ id: number; role: string; content: string; sources: any[] }[]>(
    `/chat/sessions/${sessionId}/messages`,
  )

// ---------- 流式对话（H5 浏览器下用 fetch 解析 SSE）----------
export interface StreamHandlers {
  onSession?: (id: string) => void
  onSources?: (s: any) => void
  onToken?: (t: string) => void
  onToolStart?: (t: any) => void
  onToolEnd?: (t: any) => void
  onArtifact?: (a: any) => void
  onDone?: () => void
  onError?: (e: any) => void
}

export const streamChat = (
  payload: { message: string; role: string; history?: any[]; session_id?: string },
  handlers: StreamHandlers,
) => {
  const controller = new AbortController()
  fetch(BASE + '/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal: controller.signal,
  })
    .then(async (res) => {
      if (!res.ok) {
        let detail = `HTTP ${res.status}`
        try {
          const j = await res.json()
          detail = j?.detail || JSON.stringify(j)
        } catch {}
        handlers.onError?.(new Error(detail))
        return
      }
      const reader = res.body!.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      // 按 SSE 规范分发一个完整事件块
      const dispatch = (event: string, data: string) => {
        try {
          if (event === 'session') handlers.onSession?.(data)
          else if (event === 'sources') handlers.onSources?.(JSON.parse(data))
          else if (event === 'token') handlers.onToken?.(data)
          else if (event === 'tool_start') handlers.onToolStart?.(JSON.parse(data))
          else if (event === 'tool_end') handlers.onToolEnd?.(JSON.parse(data))
          else if (event === 'artifact') handlers.onArtifact?.(JSON.parse(data))
          else if (event === 'done') handlers.onDone?.()
        } catch (e) {
          console.error('[SSE] 事件解析失败', event, e)
        }
      }

      // 事件块以空行（\n\n 或 \r\n\r\n）分隔；同一块内多行 data: 用 \n 重连（sse_starlette 会把
      // 含换行的 chunk 拆成多行 data:，必须重组，否则 markdown 结构被毁）。
      // data 内容只剥掉冒号后至多一个前导空格（规范），绝不可 trim —— token 的首尾空格/换行
      // 本身就是内容的一部分。
      const drain = () => {
        const sepRe = /\r?\n\r?\n/
        let m: RegExpMatchArray | null
        while ((m = buffer.match(sepRe))) {
          const block = buffer.slice(0, m.index!)
          buffer = buffer.slice(m.index! + m[0].length)
          let event = ''
          const dataLines: string[] = []
          for (const line of block.split(/\r?\n/)) {
            if (line.startsWith('event:')) {
              event = line.slice(6).trim()
            } else if (line.startsWith('data:')) {
              let d = line.slice(5)
              if (d.startsWith(' ')) d = d.slice(1)
              dataLines.push(d)
            }
          }
          if (event) dispatch(event, dataLines.join('\n'))
        }
      }

      const read = () => {
        reader.read().then(({ done, value }) => {
          if (done) {
            drain()
            return
          }
          buffer += decoder.decode(value, { stream: true })
          drain()
          read()
        })
      }
      read()
    })
    .catch((e) => {
      if (e.name !== 'AbortError') handlers.onError?.(e)
    })
  return controller
}

export default { request }
