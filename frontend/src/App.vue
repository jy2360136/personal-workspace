<script setup lang="ts">
import { onMounted } from 'vue'
import { useAuthStore } from './stores/auth'
const auth = useAuthStore()
onMounted(() => auth.check())
</script>

<template>
  <router-view v-if="!auth.loading" />
  <div v-else class="flex min-h-screen items-center justify-center text-sm text-[#777970]">加载 Personal AI OS...</div>
</template>
