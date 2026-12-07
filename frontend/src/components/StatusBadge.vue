<script setup lang="ts">
const props = defineProps<{ status: string; label?: string }>()
const map: Record<string, string> = {
  pending: 'bg-amber-50 text-amber-700 border-amber-200',
  pending_review: 'bg-amber-50 text-amber-700 border-amber-200',
  accepted: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  rejected: 'bg-rose-50 text-rose-700 border-rose-200',
  queued: 'bg-slate-50 text-slate-600 border-slate-200',
  processing: 'bg-blue-50 text-blue-700 border-blue-200',
  failed: 'bg-rose-50 text-rose-700 border-rose-200',
  active: 'bg-blue-50 text-blue-700 border-blue-200',
  completed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  ready: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  captured: 'bg-slate-50 text-slate-600 border-slate-200',
  processed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  discarded: 'bg-[#f1f1ed] text-[#777970] border-[#d8d8d1]',
  classified: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  unassigned: 'bg-sky-50 text-sky-700 border-sky-200',
}
const labels: Record<string, string> = {
  pending: '待审核',
  pending_review: '待审核',
  accepted: '已采纳',
  rejected: '已废弃',
  discarded: '已废弃',
  classified: '已归类',
  unassigned: '未归类',
  queued: '排队中',
  processing: '处理中',
  failed: '处理失败',
  active: '进行中',
  completed: '已完成',
  ready: '已就绪',
  captured: '已捕获',
  processed: '已处理',
}
</script>

<template>
  <span class="inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium" :class="map[props.status] || 'bg-[#f2f2ee] text-[#686a61] border-[#deded8]'">
    {{ props.label || labels[props.status] || props.status }}
  </span>
</template>
