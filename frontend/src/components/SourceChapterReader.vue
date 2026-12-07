<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { ChevronDown, ChevronUp } from 'lucide-vue-next'
import type { AiNote, SourceItem, SourceSection } from '../api/client'

const props = defineProps<{ source: SourceItem; notes: AiNote[]; activeNoteId?: string | null }>()
const emit = defineEmits<{ openNote: [noteId: string] }>()
const rootRef = ref<HTMLElement | null>(null)
const expanded = ref<Set<string>>(new Set())
const flashingAnchorId = ref('')

const sourceText = computed(() => {
  if (props.source.transcript_text?.trim()) return props.source.transcript_text.trim()
  return (props.source.messages || []).map((item) => item.content.trim()).filter(Boolean).join('\n\n')
})
const sourceChars = computed(() => Array.from(sourceText.value))

const sections = computed<SourceSection[]>(() => {
  if (props.source.sections?.length) return [...props.source.sections].sort((a, b) => a.ordinal - b.ordinal)
  if (!sourceText.value) return []
  return [{
    id: `fallback-${props.source.id}`,
    ordinal: 0,
    title: props.source.source_type === 'idea' ? '随想原文' : '全文',
    summary: props.source.source_type === 'idea' ? '' : props.source.summary || '',
    start_offset: 0,
    end_offset: sourceChars.value.length,
  }]
})

function sliceText(start: number, end: number): string {
  return sourceChars.value.slice(Math.max(0, start), Math.max(0, end)).join('')
}

function toggleSection(id: string) {
  const next = new Set(expanded.value)
  next.has(id) ? next.delete(id) : next.add(id)
  expanded.value = next
}

function noteSection(note: AiNote): SourceSection | undefined {
  if (note.anchor_start == null || note.anchor_end == null) return undefined
  return sections.value.find((section) => note.anchor_start! >= section.start_offset && note.anchor_start! < section.end_offset)
}

function segmentsFor(section: SourceSection) {
  const anchors = props.notes
    .filter((note) => note.anchor_start != null && note.anchor_end != null)
    .filter((note) => note.anchor_start! >= section.start_offset && note.anchor_end! <= section.end_offset)
    .sort((a, b) => (a.anchor_start || 0) - (b.anchor_start || 0))
  const segments: Array<{ text: string; noteId?: string; active: boolean }> = []
  let cursor = section.start_offset
  for (const note of anchors) {
    const start = note.anchor_start!
    const end = note.anchor_end!
    if (start < cursor) continue
    if (start > cursor) segments.push({ text: sliceText(cursor, start), active: false })
    segments.push({ text: sliceText(start, end), noteId: note.id, active: props.activeNoteId === note.id || flashingAnchorId.value === note.id })
    cursor = end
  }
  if (cursor < section.end_offset) segments.push({ text: sliceText(cursor, section.end_offset), active: false })
  return segments
}

async function focusNoteAnchor(noteId: string) {
  const note = props.notes.find((item) => item.id === noteId)
  const section = note ? noteSection(note) : undefined
  if (!note || !section) return false
  expanded.value = new Set([...expanded.value, section.id])
  flashingAnchorId.value = noteId
  await nextTick()
  const target = rootRef.value?.querySelector<HTMLElement>(`[data-anchor-note="${CSS.escape(noteId)}"]`)
  target?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  window.setTimeout(() => {
    if (flashingAnchorId.value === noteId) flashingAnchorId.value = ''
  }, 1600)
  return true
}

watch(() => props.source.id, () => {
  expanded.value = new Set(sections.value.slice(0, 1).map((section) => section.id))
  flashingAnchorId.value = ''
}, { immediate: true })

watch(sections, (items) => {
  if (!expanded.value.size && items.length) expanded.value = new Set([items[0].id])
})

watch(() => props.activeNoteId, async (noteId) => {
  if (noteId) await focusNoteAnchor(noteId)
})

defineExpose({ focusNoteAnchor })
</script>

<template>
  <div ref="rootRef" data-testid="chapter-reader" class="source-chapter-reader space-y-3">
    <article v-for="(section, index) in sections" :key="section.id" class="overflow-hidden rounded-xl border border-[#e2e2dc] bg-white">
      <div class="flex items-start gap-3 px-4 py-3">
        <div class="mt-0.5 shrink-0 rounded-md bg-[#f0f0eb] px-2 py-1 text-[11px] font-semibold tabular-nums text-[#6c6e65]">{{ String(index + 1).padStart(2, '0') }}</div>
        <div class="min-w-0 flex-1">
          <div class="text-[15px] font-semibold leading-6 text-[#2e3029]">{{ section.title }}</div>
          <p v-if="section.summary" class="mt-1 whitespace-pre-wrap text-[13px] leading-6 text-[#65675f]">{{ section.summary }}</p>
        </div>
        <button class="btn btn-secondary shrink-0 px-2.5 py-1.5 text-xs" @click="toggleSection(section.id)">
          <ChevronUp v-if="expanded.has(section.id)" :size="13" />
          <ChevronDown v-else :size="13" />
          {{ expanded.has(section.id) ? '收起原文' : '展开原文' }}
        </button>
      </div>
      <div v-if="expanded.has(section.id)" class="border-t border-[#ecece7] bg-[#fbfbf8] px-4 py-3">
        <div class="whitespace-pre-wrap text-sm leading-7 text-[#43453e]">
          <template v-for="(segment, segmentIndex) in segmentsFor(section)" :key="`${section.id}-${segmentIndex}`">
            <mark
              v-if="segment.noteId"
              :data-anchor-note="segment.noteId"
              class="cursor-pointer rounded px-0.5 py-0.5 underline decoration-1 underline-offset-2 transition"
              :class="segment.active ? 'bg-sky-200 text-[#20251f] decoration-sky-600' : 'bg-sky-50 text-[#39453f] decoration-sky-400 hover:bg-sky-100'"
              role="button"
              tabindex="0"
              title="查看对应 AI 知识卡"
              @click="emit('openNote', segment.noteId)"
              @keydown.enter.prevent="emit('openNote', segment.noteId)"
              @keydown.space.prevent="emit('openNote', segment.noteId)"
            >{{ segment.text }}</mark>
            <span v-else>{{ segment.text }}</span>
          </template>
        </div>
      </div>
    </article>
    <div v-if="!sections.length" class="rounded-xl border border-dashed border-[#d9d9d2] bg-white px-3 py-4 text-center text-[13px] leading-6 text-[#7d7f76]">这个来源还没有可展示的原文。</div>
  </div>
</template>
