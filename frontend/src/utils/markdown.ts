/**
 * markdown-it 单例与渲染定制
 *
 * 设计目的:
 * 1. 全局复用同一个 md 实例,避免每条消息各建一份(highlight.js 语言注册开销较大)
 * 2. 通过 renderer rules 在渲染层注入代码块复制按钮,避免对 v-html 字符串做正则后处理
 *    (字符串后处理依赖 `<pre class="hljs">` 的精确格式,markdown-it 升级后易失效)
 * 3. 链接协议白名单过滤:linkify 自动转换的 URL 仅允许 http/https/mailto/tel,
 *    阻止 javascript:/data: 等危险协议,消除 XSS 残留风险。
 */
import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js'

let _md: MarkdownIt | null = null

// 允许的链接协议白名单(http/https/mailto/tel/相对路径/锚点)
// 其他协议(javascript:/data:/vbscript: 等)的 href 会被替换为 '#'
const SAFE_HREF_PATTERN = /^(https?:|mailto:|tel:|\/|#|\.)/i

/**
 * 获取 markdown-it 单例
 * 首次调用时构建实例,并覆盖 fence 渲染规则以注入复制按钮
 */
export function getMarkdownRenderer(): MarkdownIt {
  if (_md) return _md

  // 显式标注 instance 类型,避免自引用 highlight 闭包导致隐式 any(TS7022)
  const instance: MarkdownIt = new MarkdownIt({
    html: false, // 禁用内联 HTML,降低 XSS 风险
    linkify: true,
    breaks: true,
    // 标注参数与返回类型,解决 highlight 隐式 any 返回(TS7023)
    highlight(str: string, lang: string): string {
      if (lang && hljs.getLanguage(lang)) {
        try {
          return (
            '<pre class="hljs"><code>' +
            hljs.highlight(str, { language: lang }).value +
            '</code></pre>'
          )
        } catch {
          // 高亮失败时回退到转义输出
        }
      }
      return '<pre class="hljs"><code>' + instance.utils.escapeHtml(str) + '</code></pre>'
    },
  })

  // 覆盖 fence 渲染规则:在 <pre> 内注入复制按钮
  // 使用 renderer.rules.fence 而非字符串后处理,升级 markdown-it 不受影响
  // 回调参数类型通过赋值目标(RenderRule | undefined)上下文推断,无需显式标注(TS7006)
  const originalFence = instance.renderer.rules.fence
  instance.renderer.rules.fence = (tokens, idx, options, env, self) => {
    const code = originalFence
      ? originalFence.call(instance.renderer.rules, tokens, idx, options, env, self)
      : self.renderToken(tokens, idx, options)
    // 仅当确实是代码块时注入按钮(默认 fence 输出 <pre class="hljs">)
    if (code.startsWith('<pre')) {
      return code.replace('<pre', '<pre data-copyable').replace(
        '</pre>',
        '<button class="copy-code-btn" type="button" aria-label="复制代码">复制</button></pre>',
      )
    }
    return code
  }

  // 链接协议白名单过滤:覆盖 link_open 渲染规则,拦截危险协议
  // linkify:true 会自动将 URL 文本转为 <a>,旧版本或某些配置下存在 javascript:/data: 绕过
  const originalLinkOpen = instance.renderer.rules.link_open
  instance.renderer.rules.link_open = (tokens, idx, options, env, self) => {
    const token = tokens[idx]
    const href = token.attrGet('href') ?? ''
    // 非白名单协议:替换 href 为 '#',阻断 XSS 跳转
    if (href && !SAFE_HREF_PATTERN.test(href)) {
      token.attrSet('href', '#')
      // 阻止默认点击行为,避免 '#' 改变 URL hash
      token.attrSet('onclick', 'event.preventDefault()')
    }
    // 外部链接(https://)强制 target="_blank" + rel="noopener noreferrer"
    if (/^https?:\/\//i.test(href)) {
      token.attrSet('target', '_blank')
      token.attrSet('rel', 'noopener noreferrer')
    }
    return originalLinkOpen
      ? originalLinkOpen.call(instance.renderer.rules, tokens, idx, options, env, self)
      : self.renderToken(tokens, idx, options)
  }

  _md = instance
  // 返回 instance(非 null)而非 _md(MarkdownIt | null),避免 TS2322
  return instance
}
