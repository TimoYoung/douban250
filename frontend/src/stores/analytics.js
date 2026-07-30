import { defineStore } from 'pinia'
import {
  fetchDashboard,
  fetchOverlap,
  fetchUniqueMovies,
  fetchDistribution,
  fetchVersionTags,
  fetchRecentDebuts,
  fetchRecentDrops,
} from '../api/index.js'

// 模块级请求计数器，非响应式（无需触发 Vue 依赖通知）
let distRequestId = 0
let overlapRequestId = 0

export const useAnalyticsStore = defineStore('analytics', {
  state: () => ({
    // Dashboard V2
    dashboard: null,
    dashboardLoading: false,

    // Cross-platform overlap + unique movies
    overlap: null,
    uniqueMovies: null,

    // Distribution (single source)
    distribution: null,

    // Distribution (compare mode)
    compareDistribution: null,

    // Version tags for timeline
    versionTags: { douban: [], imdb: [] },

    // Recent debuts (最近首次入榜)
    recentDebuts: { douban: [], imdb: [] },

    // Recent drops (最近跌出榜)
    recentDrops: { douban: [], imdb: [] },
  }),

  actions: {
    async loadDashboard() {
      this.dashboardLoading = true
      try {
        const { data } = await fetchDashboard()
        this.dashboard = data
      } finally {
        this.dashboardLoading = false
      }
    },

    async loadOverlapAndUnique(params = {}) {
      // 入口清空旧数据，触发 UI loading 态
      this.overlap = null
      this.uniqueMovies = null
      const myRequestId = ++overlapRequestId
      try {
        const [overlapRes, uniqueRes] = await Promise.all([
          fetchOverlap(params),
          fetchUniqueMovies(10, params),
        ])
        // 仅当请求仍为最新时才写入 store，丢弃过期请求的结果
        if (myRequestId !== overlapRequestId) return
        this.overlap = overlapRes.data
        this.uniqueMovies = uniqueRes.data
      } catch (e) {
        if (myRequestId !== overlapRequestId) return
        this.overlap = null
        this.uniqueMovies = null
        throw e
      }
    },

    async loadDistribution(source = 'douban', params = {}) {
      // 数据所有者负责生命周期：入口即清空旧数据，调用方无需手动清空
      if (source === 'compare') {
        this.compareDistribution = null
      } else {
        this.distribution = null
      }
      const myRequestId = ++distRequestId
      try {
        const { data } = await fetchDistribution(source, params)
        // 仅当请求仍为最新时才写入 store，丢弃过期请求的结果
        if (myRequestId !== distRequestId) return
        if (source === 'compare') {
          this.compareDistribution = data
        } else {
          this.distribution = data
        }
      } catch (e) {
        // 请求失败时保持 null，由调用方处理错误反馈
        if (myRequestId !== distRequestId) return
        if (source === 'compare') {
          this.compareDistribution = null
        } else {
          this.distribution = null
        }
        throw e
      }
    },

    async loadVersionTags(source = 'douban') {
      const { data } = await fetchVersionTags(source)
      this.versionTags[source] = data
    },

    async loadRecentDebuts(topN = 3) {
      const { data } = await fetchRecentDebuts(topN)
      this.recentDebuts = data
    },

    async loadRecentDrops(topN = 3) {
      const { data } = await fetchRecentDrops(topN)
      this.recentDrops = data
    },
  },
})
