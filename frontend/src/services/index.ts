import { realApi } from './api'

/** 对外暴露的统一 API(后端已全面接入,直接使用 realApi) */
export const chatApi = realApi

export { realApi }

// 文档管理接口
export * from './document'
