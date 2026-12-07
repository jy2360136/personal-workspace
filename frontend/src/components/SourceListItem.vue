<script setup lang="ts">
import { computed } from 'vue'
import { ExternalLink, FileText, Lightbulb, PlayCircle } from 'lucide-vue-next'
import { getSourceTitle, getSourceUrl, type SourceItem } from '../api/client'

const props = defineProps<{ source: SourceItem; active: boolean }>()
const emit = defineEmits<{ select: [] }>()
const iconFor = (type: string) => type === 'video' ? PlayCircle : type === 'idea' ? Lightbulb : FileText
const iconClassFor = (type: string) => type === 'idea' ? 'bg-amber-50 text-amber-700' : 'bg-[#f0f0eb] text-[#6c6e65]'
const sourceUrl = computed(() => getSourceUrl(props.source))
</script>

<template>
  <div class="w-full rounded-xl border px-3 py-2.5 transition" :class="active ? 'border-[#777b6c] bg-white shadow-sm' : 'border-transparent hover:border-[#d9d9d2] hover:bg-white/70'">
    <div class="flex items-start gap-2.5">
      <div class="mt-0.5 rounded-md p-1.5" :class="iconClassFor(source.source_type)"><component :is="iconFor(source.source_type)" :size="15" /></div>
      <button class="min-w-0 flex-1 text-left" @click="emit('select')">
        <div class="min-w-0">
          <div class="truncate text-[13px] font-semibold text-[#2c2d27]">{{ getSourceTitle(source) }}</div>
        </div>
        <div class="mt-2 flex flex-wrap gap-x-2 gap-y-1 text-[10px] text-[#74766d]">
          <span>总计 {{ source.counts.total }}</span>
          <span class="text-amber-700">待审核 {{ source.counts.pending }}</span>
          <span class="text-emerald-700">已归类 {{ source.counts.classified }}</span>
          <span class="text-sky-700">未归类 {{ source.counts.unassigned }}</span>
          <span v-if="source.counts.rejected" class="text-[#8d8e86]">已废弃 {{ source.counts.rejected }}</span>
        </div>
      </button>
      <a v-if="sourceUrl" :href="sourceUrl" target="_blank" rel="noopener noreferrer" class="mt-0.5 rounded p-1 text-[#9c9d95] transition hover:bg-[#efefe9] hover:text-[#4f5149]" title="打开原文" @click.stop>
        <ExternalLink :size="14" />
      </a>
    </div>
  </div>
</template>
