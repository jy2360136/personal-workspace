<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Sparkles } from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const username = ref('admin')
const password = ref('')
const error = ref('')
const loading = ref(false)

async function submit() {
  error.value = ''
  loading.value = true
  try {
    await auth.login(username.value, password.value)
    router.push('/inbox')
  } catch (err: any) {
    error.value = err.response?.data?.detail || '登录失败'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="flex min-h-screen items-center justify-center bg-[#f2f2ee] p-4">
    <div class="w-full max-w-sm rounded-2xl border border-[#deded7] bg-white p-7 shadow-sm">
      <div class="mb-6 flex items-center gap-3">
        <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-[#252620] text-white"><Sparkles :size="20" /></div>
        <div>
          <div class="font-semibold">Personal AI OS</div>
          <div class="text-xs text-[#8c8e84]">个人学习工作台</div>
        </div>
      </div>
      <form class="space-y-4" @submit.prevent="submit">
        <label class="block text-xs font-medium text-[#55574f]">用户名<input v-model="username" class="field mt-1.5" autocomplete="username" /></label>
        <label class="block text-xs font-medium text-[#55574f]">密码<input v-model="password" type="password" class="field mt-1.5" autocomplete="current-password" /></label>
        <p v-if="error" class="text-xs text-rose-600">{{ error }}</p>
        <button class="btn btn-primary w-full py-2.5" :disabled="loading">{{ loading ? '登录中...' : '登录' }}</button>
      </form>
      <p class="mt-4 text-center text-[11px] text-[#9b9c94]">本地开发默认：admin / admin</p>
    </div>
  </div>
</template>
