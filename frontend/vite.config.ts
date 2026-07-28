import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => {
  // 加载 .env.* 文件,第三个参数 '' 表示加载所有前缀的变量(包括 VITE_ 和非 VITE_)
  const env = loadEnv(mode, process.cwd(), '')

  // allowedHosts 支持通过环境变量配置(多个域名用逗号分隔)
  // 兼容历史硬编码的 chat.mexqf.top,作为默认兜底
  const extraHosts = (env.VITE_ALLOWED_HOSTS || '')
    .split(',')
    .map((h) => h.trim())
    .filter(Boolean)
  const allowedHosts = ['chat.mexqf.top', ...extraHosts]

  return {
    plugins: [vue()],
    server: {
      host: true,
      port: 3000,
      // 开发环境允许配置的主机访问(localhost 默认允许);
      // 未配置 VITE_ALLOWED_HOSTS 时退化为 true(允许所有,便于本地开发)
      allowedHosts: extraHosts.length > 0 ? allowedHosts : true,
      proxy: {
        '/api': {
          target: env.VITE_BACKEND_URL || 'http://127.0.0.1:8080',
          changeOrigin: true,
        },
      },
    },
    build: {
      rollupOptions: {
        output: {
          // 手动分包:将第三方依赖拆分为独立 chunk,提升缓存命中率
          // 用函数形式匹配模块路径,兼容 Rollup 新版 ManualChunks 类型
          manualChunks(id: string): string | undefined {
            if (!id.includes('node_modules')) return undefined
            // Vue 运行时与路由(pinia 同属 vue 生态,合并到 vue-vendor)
            if (id.includes('vue') || id.includes('pinia')) return 'vue-vendor'
            // HTTP 与 SSE 工具
            if (id.includes('axios')) return 'http-vendor'
            // Markdown 渲染与代码高亮
            if (id.includes('markdown-it') || id.includes('highlight.js')) {
              return 'markdown-vendor'
            }
            // 图标库
            if (id.includes('lucide-vue-next')) return 'icons-vendor'
            return undefined
          },
        },
      },
      // 生成 sourcemap 便于生产环境排查问题(不影响运行性能)
      sourcemap: false,
      // chunk 大小警告阈值(KB)
      chunkSizeWarningLimit: 1000,
    },
  }
})
