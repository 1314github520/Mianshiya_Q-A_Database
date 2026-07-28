/**
 * 剪贴板工具
 *
 * 优先使用现代 navigator.clipboard API,
 * 在非 HTTPS、无 Permissions Policy 或用户拒绝授权等场景下回退到 execCommand,
 * 保证 HTTP 域名(如本地开发、自定义域名)下复制功能依然可用。
 */

/**
 * 复制文本到剪贴板,带回退策略
 * @param text 待复制的文本
 * @returns 是否复制成功
 */
export async function copyText(text: string): Promise<boolean> {
  // 优先走现代 API
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch {
      // 权限被拒或被 Policy 禁用,继续走回退
    }
  }

  // 回退到 execCommand(同步 API,兼容老浏览器与非 HTTPS 环境)
  try {
    const textarea = document.createElement('textarea')
    textarea.value = text
    // 移出视口避免闪烁
    textarea.style.position = 'fixed'
    textarea.style.top = '-1000px'
    textarea.style.opacity = '0'
    document.body.appendChild(textarea)
    textarea.focus()
    textarea.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(textarea)
    return ok
  } catch {
    return false
  }
}
