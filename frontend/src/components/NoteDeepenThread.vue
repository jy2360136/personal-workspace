<script setup lang="ts">
import { ref } from 'vue'
import { LoaderCircle, Send } from 'lucide-vue-next'
import { api, type AiNote } from '../api/client'

const props = defineProps<{ note: AiNote }>()
const sessionId = ref('')
const transcript = ref<Array<{ role: 'user' | 'assistant'; content: string }>>([])
const input = ref('')
const loading = ref(false)
const error = ref('')
const currentRound = ref(0)

async function ensureSession() {
  if (sessionId.value) return
  loading.value = true
  error.value = ''
  try {
    const { data } = await api.post('/notes/' + props.note.id + '/grilling/start', {}, { timeout: 30000 })
    sessionId.value = data.id
    currentRound.value = data.current_round || 0
    transcript.value = (data.transcript || []).filter((item: any) => item.role === 'user' || item.role === 'assistant')
  } catch (err: any) {
    error.value = err.response?.data?.detail || '无法开始深入讨论'
  } finally {
    loading.value = false
  }
}

async function send() {
  const message = input.value.trim()
  if (!message || loading.value) return
  if (!sessionId.value) await ensureSession()
  if (!sessionId.value) return
  input.value = ''
  error.value = ''
  transcript.value = [...transcript.value, { role: 'user', content: message }]
  loading.value = true
  try {
    const { data } = await api.post('/grilling/' + sessionId.value + '/chat', { message }, { timeout: 180000 })
    transcript.value = (data.transcript || []).filter((item: any) => item.role === 'user' || item.role === 'assistant')
    currentRound.value = data.current_round || currentRound.value
  } catch (err: any) {
    error.value = err.response?.data?.detail || '深入讨论失败，请检查本地模型配置'
  } finally {
    loading.value = false
  }
}

void ensureSession()
</script>

<template>
  <div class="mt-4 border-t border-[#ecece7] pt-4">
    <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
      <div>
        <div class="text-sm font-semibold text-[#41433c]">继续探讨这条笔记</div>
        <div class="mt-1 text-xs leading-5 text-[#7f8178]">你的质疑和 AI 回复会持续汇总到这张卡片。</div>
      </div>
      <span class="rounded-full bg-[#f1f1eb] px-2.5 py-1 text-xs text-[#707269]">已讨论 {{ currentRound }} 轮</span>
    </div>

    <div v-if="transcript.length" class="mb-3 max-h-80 space-y-2.5 overflow-y-auto rounded-xl bg-[#f8f8f5] p-3 scrollbar-thin">
      <div v-for="(item, index) in transcript" :key="index" class="flex" :class="item.role === 'user' ? 'justify-end' : 'justify-start'">
        <div class="max-w-[88%] whitespace-pre-wrap rounded-2xl px-4 py-3 text-sm leading-7" :class="item.role === 'user' ? 'rounded-br-md bg-[#292a25] text-white' : 'rounded-bl-md border border-[#e2e2dc] bg-white text-[#4e5048]'">{{ item.content }}</div>
      </div>
    </div>

    <div v-if="error" class="mb-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-[13px] leading-6 text-rose-700">{{ error }}</div>
    <textarea v-model="input" class="field min-h-24 resize-y text-sm leading-6" :disabled="loading" placeholder="写下你的质疑、补充或反例；Ctrl + Enter 发送" @keydown.ctrl.enter.prevent="send" />
    <div class="mt-2 flex items-center justify-between gap-3">
      <span class="text-xs text-[#7f8178]">不限轮数，讨论会作为后续主题分析的材料。</span>
      <button class="btn btn-primary" :disabled="loading || !input.trim()" @click="send"><LoaderCircle v-if="loading" :size="14" class="animate-spin" /><Send v-else :size="14" /> {{ loading ? '分析中...' : '发送' }}</button>
    </div>
  </div>
</template>
