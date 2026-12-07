<script setup lang="ts">
import { Ban, WandSparkles } from 'lucide-vue-next'
import AppShell from '../components/AppShell.vue'
</script>

<template>
  <AppShell>
    <div class="flex min-h-[calc(100vh-56px)] items-center justify-center p-6 pb-24">
      <div class="max-w-lg text-center">
        <div class="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl border border-[#deded7] bg-white text-[#777970]"><WandSparkles :size="24" /></div>
        <h1 class="text-xl font-semibold">创作发布正在准备中</h1>
        <p class="mt-3 text-sm leading-7 text-[#777970]">当前阶段优先完成知识卡片审核、AI笔记归类和主题研究。内容积累稳定后开放创作与发布。</p>
        <div class="mt-5 inline-flex items-center gap-2 rounded-full border border-[#deded7] bg-white px-3 py-1.5 text-xs text-[#8a8c82]"><Ban :size="14" /> 即将开放</div>
      </div>
    </div>
  </AppShell>
</template>
