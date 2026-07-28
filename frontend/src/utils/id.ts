/**
 * 生成一个简单的唯一 id
 * 组合时间戳与随机串,足以在前端临时标识消息/会话
 */
export function genId(): string {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 8)
}
