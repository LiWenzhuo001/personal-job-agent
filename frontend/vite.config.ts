import { defineConfig } from 'vite'
import uniModule from '@dcloudio/vite-plugin-uni'
import tailwindcss from 'tailwindcss'
import autoprefixer from 'autoprefixer'

// 兼容不同版本/打包形态的导出：
// 常规版本 default 即插件函数；部分 alpha 版本把它包在 default.default 上。
function resolveUni(mod: unknown): () => any {
  const m = mod as any
  if (typeof m === 'function') return m
  if (m?.default && typeof m.default === 'function') return m.default
  if (m?.default?.default && typeof m.default.default === 'function') return m.default.default
  return m
}
const uni = resolveUni(uniModule)

export default defineConfig({
  plugins: [uni()],
  css: {
    postcss: {
      plugins: [
        tailwindcss({ config: './tailwind.config.js' }),
        autoprefixer,
      ],
    },
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    // 开发态把 /api 转发到后端（与 docker nginx 行为一致）
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
})
