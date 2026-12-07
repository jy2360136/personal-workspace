import { defineStore } from 'pinia'
import { api } from '../api/client'

export const useAuthStore = defineStore('auth', {
  state: () => ({ user: null as null | { id: string; username: string }, loading: true, initialized: false }),
  actions: {
    async check() {
      if (this.initialized) return
      this.loading = true
      try {
        const { data } = await api.get('/auth/me')
        this.user = data
      } catch {
        this.user = null
      } finally {
        this.loading = false
        this.initialized = true
      }
    },
    async login(username: string, password: string) {
      const { data } = await api.post('/auth/login', { username, password })
      this.user = data.user
    },
    async logout() {
      await api.post('/auth/logout')
      this.user = null
    },
  },
})
