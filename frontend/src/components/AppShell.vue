<script setup lang="ts">
import { useRoute, useRouter } from 'vue-router'
import { Archive, Boxes, LogOut, Sparkles, WandSparkles } from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const nav = [
  { path: '/inbox', label: '收集箱', icon: Archive },
  { path: '/topics', label: '主题工作区', icon: Boxes },
  { path: '/create', label: '创作发布', icon: WandSparkles, disabled: true },
]

async function logout() {
  await auth.logout()
  router.push('/login')
}
</script>

<template>
  <div class="min-h-screen bg-[#f7f7f5] text-[#252620]">
    <header class="sticky top-0 z-20 border-b border-[#e4e4de] bg-[#fbfbf9]/95 backdrop-blur">
      <div class="flex h-14 items-center gap-3 px-4 lg:px-6">
        <button class="flex min-w-0 items-center gap-3 text-left" @click="router.push('/inbox')">
          <div class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#24251f] text-white"><Sparkles :size="17" /></div>
          <div class="truncate text-sm font-semibold">Personal AI OS</div>
        </button>

        <nav class="hidden flex-1 items-center justify-center gap-1 md:flex">
          <button
            v-for="item in nav"
            :key="item.path"
            class="flex items-center gap-2 rounded-lg px-3 py-2 text-sm transition"
            :class="item.disabled ? 'cursor-not-allowed text-[#aaa9a1]' : route.path.startsWith(item.path) ? 'bg-[#292a25] font-semibold text-white shadow-sm' : 'text-[#64665f] hover:bg-[#efefe9]'"
            :disabled="item.disabled"
            @click="!item.disabled && router.push(item.path)"
          >
            <component :is="item.icon" :size="16" />
            <span>{{ item.label }}</span>
            <span v-if="item.disabled" class="rounded-full bg-[#e5e5df] px-1.5 py-0.5 text-[10px] text-[#8d8e86]">即将开放</span>
          </button>
        </nav>

        <div class="ml-auto flex items-center gap-2">
          <div class="hidden text-xs text-[#777970] sm:block">{{ auth.user?.username }}</div>
          <button class="btn btn-ghost px-2" title="退出登录" @click="logout"><LogOut :size="17" /></button>
        </div>
      </div>

      <nav data-testid="mobile-nav" class="grid grid-cols-3 border-t border-[#ecece7] px-3 py-1.5 md:hidden">
        <button
          v-for="item in nav"
          :key="item.path"
          class="flex min-w-0 items-center justify-center gap-1.5 rounded-lg px-2 py-2 text-xs"
          :class="item.disabled ? 'text-[#b3b3ac]' : route.path.startsWith(item.path) ? 'bg-[#292a25] font-semibold text-white' : 'text-[#66685f]'"
          :disabled="item.disabled"
          @click="!item.disabled && router.push(item.path)"
        >
          <component :is="item.icon" :size="15" />
          <span>{{ item.label }}</span>
        </button>
      </nav>
    </header>

    <main class="min-w-0">
      <slot />
    </main>
  </div>
</template>
