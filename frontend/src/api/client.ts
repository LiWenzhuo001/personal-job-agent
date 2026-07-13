import axios from 'axios'

const http = axios.create({
  baseURL: '/api',
  timeout: 60000,
})

export const uploadKB = (file: File) => {
  const fd = new FormData()
  fd.append('file', file)
  return http.post('/kb/upload', fd)
}

export const listKB = () => http.get('/kb/files')
export const deleteKB = (id: string) => http.delete(`/kb/files/${id}`)

export const generateResume = (payload: any) => http.post('/resume/generate', payload)
export const exportResume = (payload: any, format: string) =>
  http.post(`/resume/export?format=${format}`, payload, { responseType: 'blob' })

export interface StreamHandlers {
  onSources?: (s: any) => void
  onToken?: (t: string) => void
  onDone?: () => void
  onError?: (e: any) => void
}

/**
 * 调用 /api/chat 的 SSE 流式接口（POST）。
 * 通过 fetch + ReadableStream 解析 event/data 事件。
 */
export const streamChat = (
  payload: { message: string; role: string; history?: any[] },
  handlers: StreamHandlers,
) => {
  const controller = new AbortController()
  fetch('/api/chat', {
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
      const read = () => {
        reader.read().then(({ done, value }) => {
          if (done) return
          buffer += decoder.decode(value, { stream: true })
          const lines = buffer.split('\n')
          buffer = lines.pop() || ''
          let event = ''
          for (const line of lines) {
            if (line.startsWith('event:')) event = line.slice(6).trim()
            else if (line.startsWith('data:')) {
              const data = line.slice(5).trim()
              if (event === 'sources') handlers.onSources?.(JSON.parse(data))
              else if (event === 'token') handlers.onToken?.(data)
              else if (event === 'done') handlers.onDone?.()
              event = ''
            }
          }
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

export default http
