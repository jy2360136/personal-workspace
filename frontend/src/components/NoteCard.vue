<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, Link2, LocateFixed, MessagesSquare, X } from 'lucide-vue-next'
import type { AiNote } from '../api/client'
import NoteDeepenThread from './NoteDeepenThread.vue'

const props = defineProps<{ note: AiNote; selected?: boolean; readonly?: boolean; active?: boolean }>()
const emit = defineEmits<{ accept: []; reject: [reason: string]; link: []; toggleSelect: []; locate: [] }>()
const formLabel = computed(() => props.note.content_form === 'question' ? '疑问' : '结论')
const formClass = computed(() => props.note.content_form === 'question' ? 'border-sky-200 bg-sky-50 text-sky-700' : 'border-emerald-200 bg-emerald-50 text-emerald-700')
const deepenOpen = ref(false)
const rejectOpen = ref(false)
const rejectReason = ref('')

function confirmReject() {
  emit('reject', rejectReason.value.trim())
  rejectOpen.value = false
}
</script>

<template>
  <article :data-note-id="note.id" class="rounded-xl border bg-white p-4 transition hover:border-[#c9cabf]" :class="selected ? 'border-[#6e7264] ring-2 ring-[#6e7264]/10' : active ? 'border-sky-400 ring-2 ring-sky-200/70' : 'border-[#e4e4de]'">
    <div class="flex items-start gap-3">
      <button v-if="!readonly" class="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border" :class="selected ? 'border-[#34362e] bg-[#34362e] text-white' : 'border-[#c8c9c0] bg-white'" @click="emit('toggleSelect')">
        <Check v-if="selected" :size="11" />
      </button>
      <div class="min-w-0 flex-1">
        <div class="flex items-start gap-2">
          <span class="mt-1 shrink-0 rounded-md border px-2 py-0.5 text-[11px] font-semibold" :class="formClass">{{ formLabel }}</span>
          <h3 class="min-w-0 text-base font-semibold leading-7 text-[#24251f]">{{ note.title }}</h3>
        </div>
        <p class="mt-2 whitespace-pre-wrap text-[15px] leading-7 text-[#43453e]">{{ note.content }}</p>
        <div v-if="note.original_excerpt" class="mt-3 rounded-lg bg-[#f7f7f3] px-3.5 py-2.5 text-sm leading-6 text-[#62645b]">
          <span class="font-medium text-[#62645c]">原文：</span>{{ note.original_excerpt }}
        </div>
        <div v-if="note.topics.length" class="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[#7f8178]">
          <span>主题：{{ note.topics.map((item) => item.name).join('、') }}</span>
        </div>
        <div v-if="!readonly" class="mt-3 flex flex-wrap gap-2">
          <button v-if="note.anchor_start != null && note.anchor_end != null" class="btn btn-secondary" @click="emit('locate')"><LocateFixed :size="14" /> 定位原文</button>
          <button class="btn btn-primary" :disabled="note.review_status === 'accepted'" @click="emit('accept')"><Check :size="14" /> {{ note.review_status === 'accepted' ? '已采纳' : '采纳' }}</button>
          <button class="btn btn-danger" @click="rejectOpen = !rejectOpen"><X :size="14" /> {{ rejectOpen ? '取消废弃' : '废弃' }}</button>
          <button class="btn btn-secondary" @click="emit('link')"><Link2 :size="14" /> 关联主题</button>
          <button class="btn btn-secondary" @click="deepenOpen = !deepenOpen"><MessagesSquare :size="14" /> {{ deepenOpen ? '收起讨论' : '继续深入' }}</button>
        </div>
        <div v-if="rejectOpen && !readonly" class="mt-3 rounded-lg border border-rose-200 bg-rose-50/70 p-3">
          <label class="block text-[13px] font-medium text-rose-800">为什么废弃这条 AI 笔记？<span class="ml-1 font-normal text-rose-600">可选，会用于优化后续生成</span></label>
          <textarea v-model="rejectReason" class="field mt-2 min-h-24 resize-y bg-white text-sm leading-6" maxlength="4000" placeholder="例如：这条只是商业推广，对我的学习目标没有价值。"></textarea>
          <div class="mt-2 flex flex-wrap justify-end gap-2">
            <button class="btn btn-secondary" @click="rejectOpen = false">取消</button>
            <button class="btn btn-danger" @click="confirmReject"><X :size="14" /> 确认废弃</button>
          </div>
        </div>
        <NoteDeepenThread v-if="deepenOpen && !readonly" :note="note" />
      </div>
    </div>
  </article>
</template>
