/**
 * 通用格式化工具
 * 抽取自 DocumentItem.vue,供文档、会话、消息等组件复用
 */

/**
 * 格式化文件大小为 B/KB/MB
 * @param bytes 字节数
 * @returns 形如 "1.2 KB" 的可读字符串
 */
export function formatSize(bytes: number): string {
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

/**
 * 格式化 ISO 时间为 YYYY-MM-DD HH:mm
 * @param iso ISO 8601 时间字符串
 * @returns 本地可读时间,解析失败时原样返回
 */
export function formatTime(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const pad = (n: number) => n.toString().padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}
