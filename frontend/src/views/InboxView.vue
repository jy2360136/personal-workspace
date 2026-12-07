<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { CheckCheck, ChevronDown, CirclePlus, ExternalLink, FileText, LoaderCircle, RefreshCw, Search, Trash2, X } from 'lucide-vue-next'
import { api, getSourceTitle, type AiNote, type SourceItem, type TopicItem } from '../api/client'
import AppShell from '../components/AppShell.vue'
import Modal from '../components/Modal.vue'
import NoteCard from '../components/NoteCard.vue'
import SourceChapterReader from '../components/SourceChapterReader.vue'
import SourceListItem from '../components/SourceListItem.vue'
import StatusBadge from '../components/StatusBadge.vue'

const loading = ref(true)
const sources = ref<SourceItem[]>([])
const selectedSource = ref<SourceItem | null>(null)
const filter = ref<'pending' | 'classified' | 'unassigned' | 'discarded'>('pending')
const sourceFilter = ref<'pending' | 'processed' | 'discarded'>('pending')
const query = ref('')
const selectedIds = ref<Set<string>>(new Set())
const error = ref('')
const quickOpen = ref(false)
const quickText = ref('')
const quickSubmitting = ref(false)
const linkNote = ref<AiNote | null>(null)
const topics = ref<TopicItem[]>([])
const domains = ref<Array<{ id: string; name: string }>>([])
const targetType = ref<'existing' | 'new' | 'subtopic'>('existing')
const selectedTopicId = ref('')
const newTopicName = ref('')
const domainId = ref('')
const parentTopicId = ref('')
const proposalReason = ref('')
const saving = ref(false)
const discarding = ref(false)
const notesPanelRef = ref<HTMLElement | null>(null)
const sourceReaderRef = ref<{ focusNoteAnchor: (noteId: string) => Promise<boolean> } | null>(null)
const activeNoteId = ref('')
const returnNoteId = ref('')
const savedNoteScrollTop = ref(0)

const visibleNotes = computed(() => (selectedSource.value?.notes || []).filter((note) => {
  if (filter.value === 'pending') return note.review_status === 'pending'
  if (filter.value === 'classified') return note.review_status === 'accepted' && (note.topic_status === 'linked' || Boolean(note.primary_topic_id))
  if (filter.value === 'unassigned') return note.review_status === 'accepted' && note.topic_status === 'unassigned'
  if (filter.value === 'discarded') return note.review_status === 'rejected'
  return true
}))
const filterCounts = computed(() => {
  const notes = selectedSource.value?.notes || []
  return {
    pending: notes.filter((note) => note.review_status === 'pending').length,
    classified: notes.filter((note) => note.review_status === 'accepted' && (note.topic_status === 'linked' || Boolean(note.primary_topic_id))).length,
    unassigned: notes.filter((note) => note.review_status === 'accepted' && note.topic_status === 'unassigned').length,
    discarded: notes.filter((note) => note.review_status === 'rejected').length,
  }
})
const filterLabel = computed(() => ({ pending: '待审核', classified: '已归类', unassigned: '未归类', discarded: '已废弃' }[filter.value]))
const filterTabs = computed(() => [
  { id: 'pending' as const, label: '待审核', count: filterCounts.value.pending, description: '尚未采纳或拒绝的 AI 笔记' },
  { id: 'classified' as const, label: '已归类', count: filterCounts.value.classified, description: '已采纳并且已经关联主题的 AI 笔记' },
  { id: 'unassigned' as const, label: '未归类', count: filterCounts.value.unassigned, description: '已采纳但还没有关联主题的 AI 笔记' },
  { id: 'discarded' as const, label: '已废弃', count: filterCounts.value.discarded, description: '已经废弃的 AI 笔记' },
])
const sourceFilterCounts = computed(() => ({
  pending: sources.value.filter((source) => source.user_state === 'pending').length,
  processed: sources.value.filter((source) => source.user_state === 'processed').length,
  discarded: sources.value.filter((source) => source.user_state === 'discarded').length,
}))
const sourceFilterTabs = computed(() => [
  { id: 'pending' as const, label: '待处理', count: sourceFilterCounts.value.pending },
  { id: 'processed' as const, label: '已处理', count: sourceFilterCounts.value.processed },
  { id: 'discarded' as const, label: '已废弃', count: sourceFilterCounts.value.discarded },
])
const visibleSources = computed(() => sources.value.filter((source) => source.user_state === sourceFilter.value))
const allTopics = computed(() => {
  const flatten = (items: TopicItem[], depth = 0): Array<TopicItem & { depth: number }> => items.flatMap((item) => [{ ...item, depth }, ...flatten(item.children || [], depth + 1)])
  return flatten(topics.value)
})
const parentCandidates = computed(() => allTopics.value.filter((item) => item.node_type === 'topic'))
const sourceUrl = computed(() => {
  if (selectedSource.value?.url) return selectedSource.value.url
  const messageText = (selectedSource.value?.messages || []).map((item) => item.content).join(' ')
  return messageText.match(/https?:\/\/[^\s<>()\[\]{}]+/)?.[0] || ''
})
const transcriptText = computed(() => selectedSource.value?.transcript_text?.trim() || '')
const sourceTypeLabel = computed(() => {
  const source = selectedSource.value
  if (!source) return ''
  const platform = source.platform?.trim()
  if (source.source_type === 'idea') return '个人随想'
  if (source.source_type === 'article') return platform ? `文章 · ${platform}` : '文章'
  if (source.source_type === 'video') return platform || '视频'
  return platform || source.source_type
})
const uploadTimeLabel = computed(() => {
  const value = selectedSource.value?.messages?.[0]?.received_at || selectedSource.value?.created_at
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const parts = Object.fromEntries(new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
  }).formatToParts(date).map((part) => [part.type, part.value]))
  return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}`
})
const evidenceLabel = computed(() => {
  if (selectedSource.value?.source_type === 'idea') return '随想原文'
  if (selectedSource.value?.source_type === 'article') return '文章原文'
  return transcriptText.value ? '字幕原文' : '原始输入'
})
const evidenceDescription = computed(() => {
  if (selectedSource.value?.source_type === 'idea') return 'AI 笔记基于下列随想原文生成'
  if (selectedSource.value?.source_type === 'article') return 'AI 笔记基于下列文章原文生成'
  return transcriptText.value ? 'AI 笔记基于下列字幕文稿生成' : '字幕尚未生成，先展示原始输入'
})
const sourceStageLabel = computed(() => ({
  pending_review: '待审核',
  queued: '排队中',
  processing: '处理中',
  parsing: '解析中',
  completed: '已完成',
  ready: '已就绪',
  failed: '处理失败',
  captured: '已接收',
}[selectedSource.value?.processing_stage || ''] || selectedSource.value?.processing_stage || '已接收'))


async function loadMeta() {
  const [topicRes, domainRes] = await Promise.all([api.get('/topics/tree'), api.get('/domains')])
  topics.value = topicRes.data
  domains.value = domainRes.data
}

async function loadSources(keepSelection = true) {
  loading.value = true
  error.value = ''
  try {
    const { data } = await api.get('/inbox/sources', { params: { q: query.value } })
    sources.value = data.items
    if (sourceFilter.value === 'pending' && sourceFilterCounts.value.pending === 0) {
      if (sourceFilterCounts.value.processed > 0) sourceFilter.value = 'processed'
      else if (sourceFilterCounts.value.discarded > 0) sourceFilter.value = 'discarded'
    }
    const available = sources.value.filter((item) => item.user_state === sourceFilter.value)
    if (!keepSelection || !selectedSource.value || !available.some((item) => item.id === selectedSource.value?.id)) {
      selectedSource.value = available.find((item) => (item.counts[filter.value] || 0) > 0) || available[0] || null
    }
    if (selectedSource.value) await selectSource(selectedSource.value.id, false)
  } catch (err: any) {
    error.value = err.response?.data?.detail || '加载收集箱失败'
  } finally {
    loading.value = false
  }
}

async function selectSource(id: string, clearSelection = true) {
  const { data } = await api.get(`/sources/${id}`)
  selectedSource.value = data
  if (filter.value === 'pending' && data.counts.pending === 0) {
    if (data.counts.classified > 0) filter.value = 'classified'
    else if (data.counts.unassigned > 0) filter.value = 'unassigned'
  }
  activeNoteId.value = ''
  returnNoteId.value = ''
  savedNoteScrollTop.value = 0
  const current = sources.value.find((item) => item.id === id)
  if (current) Object.assign(current, { ...data, notes: undefined })
  if (clearSelection) selectedIds.value.clear()
}

async function accept(note: AiNote) {
  await api.post(`/notes/${note.id}/accept`)
  await selectSource(note.source_id)
  await loadSources()
}

async function reject(note: AiNote, reason = '') {
  await api.post(`/notes/${note.id}/reject`, { reason })
  selectedIds.value.delete(note.id)
  await selectSource(note.source_id)
  await loadSources()
}

async function bulk(action: 'accept' | 'reject') {
  if (!selectedIds.value.size) return
  await api.post('/notes/bulk-action', { note_ids: [...selectedIds.value], action })
  selectedIds.value.clear()
  if (selectedSource.value) await selectSource(selectedSource.value.id)
  await loadSources()
}

function toggleNote(id: string) {
  const next = new Set(selectedIds.value)
  next.has(id) ? next.delete(id) : next.add(id)
  selectedIds.value = next
}

function openLink(note: AiNote) {
  linkNote.value = note
  targetType.value = 'existing'
  selectedTopicId.value = ''
  newTopicName.value = note.title.slice(0, 60)
  domainId.value = domains.value[0]?.id || ''
  parentTopicId.value = ''
  proposalReason.value = ''
}

async function submitLink() {
  if (!linkNote.value) return
  saving.value = true
  try {
    if (targetType.value === 'existing') {
      if (!selectedTopicId.value) throw new Error('请选择主题')
      await api.post(`/notes/${linkNote.value.id}/link-topic`, { topic_id: selectedTopicId.value, relation_type: 'primary' })
    } else {
      const { data } = await api.post('/topic-proposals', {
        note_ids: [linkNote.value.id],
        proposed_name: newTopicName.value,
        proposal_type: targetType.value === 'subtopic' ? 'subtopic' : 'new',
        suggested_parent_id: targetType.value === 'subtopic' ? parentTopicId.value : null,
        description: '',
        reason: proposalReason.value,
      })
      if (targetType.value === 'new' && domainId.value) {
        await api.post(`/topic-proposals/${data.id}/accept`)
      }
    }
    linkNote.value = null
    await loadMeta()
    if (selectedSource.value) await selectSource(selectedSource.value.id)
    await loadSources()
  } catch (err: any) {
    error.value = err.response?.data?.detail || err.message || '保存失败'
  } finally {
    saving.value = false
  }
}

function filterForNote(note: AiNote): typeof filter.value {
  if (note.review_status === 'pending') return 'pending'
  if (note.review_status === 'rejected') return 'discarded'
  if (note.review_status === 'accepted' && note.topic_status === 'unassigned') return 'unassigned'
  return 'classified'
}

async function scrollToNote(noteId: string) {
  await nextTick()
  const container = notesPanelRef.value
  const target = container?.querySelector<HTMLElement>(`[data-note-id="${CSS.escape(noteId)}"]`)
  if (!container || !target) return
  const containerRect = container.getBoundingClientRect()
  const targetRect = target.getBoundingClientRect()
  container.scrollTo({ top: container.scrollTop + targetRect.top - containerRect.top - 16, behavior: 'auto' })
}

async function openNoteFromSource(noteId: string) {
  const note = selectedSource.value?.notes?.find((item) => item.id === noteId)
  if (!note) return
  filter.value = filterForNote(note)
  activeNoteId.value = noteId
  await scrollToNote(noteId)
}

async function locateNoteOrigin(note: AiNote) {
  if (note.anchor_start == null || note.anchor_end == null) return
  savedNoteScrollTop.value = notesPanelRef.value?.scrollTop || 0
  activeNoteId.value = note.id
  returnNoteId.value = note.id
  await nextTick()
  await sourceReaderRef.value?.focusNoteAnchor(note.id)
}

async function returnToActiveNote() {
  if (!returnNoteId.value) return
  const targetTop = savedNoteScrollTop.value
  await nextTick()
  const container = notesPanelRef.value
  if (container) {
    container.scrollTop = targetTop
    window.requestAnimationFrame(() => { container.scrollTop = targetTop })
  }
  returnNoteId.value = ''
}

async function discardSelectedSource() {
  const source = selectedSource.value
  if (!source || source.user_state === 'discarded' || discarding.value) return
  if (!window.confirm('确认废弃这张来源卡片？来源会移入“已废弃”，原始消息仍会保留。')) return
  discarding.value = true
  error.value = ''
  try {
    await api.post(`/sources/${source.id}/discard`)
    selectedSource.value = null
    await loadSources(false)
  } catch (err: any) {
    error.value = err.response?.data?.detail || '废弃来源失败'
  } finally {
    discarding.value = false
  }
}

async function submitQuick() {
  if (!quickText.value.trim()) return
  quickSubmitting.value = true
  try {
    await api.post('/quick-input', { content: quickText.value })
    quickText.value = ''
    quickOpen.value = false
    await loadSources(false)
  } catch (err: any) {
    error.value = err.response?.data?.detail || '提交失败'
  } finally {
    quickSubmitting.value = false
  }
}

onMounted(async () => {
  await Promise.all([loadMeta(), loadSources(false)])
})
watch(filter, () => {
  const current = selectedSource.value
  if (current && (current.counts[filter.value] || 0) > 0) return
  const candidate = visibleSources.value.find((item) => (item.counts[filter.value] || 0) > 0) || visibleSources.value[0]
  if (candidate) selectSource(candidate.id)
})
watch(sourceFilter, () => {
  const candidate = visibleSources.value.find((item) => (item.counts[filter.value] || 0) > 0) || visibleSources.value[0]
  if (candidate) selectSource(candidate.id)
})
</script>

<template>
  <AppShell>
    <div class="flex min-h-[calc(100vh-56px)] flex-col">

      <div class="flex min-h-0 flex-1 flex-col lg:flex-row">
        <aside class="w-full border-b border-[#e4e4de] bg-[#f1f1ed] p-3 lg:w-[360px] lg:shrink-0 xl:w-[380px] lg:border-b-0 lg:border-r">
          <div class="mb-3 flex items-center gap-2">
            <div data-testid="source-filter-tabs" class="grid min-w-0 flex-1 grid-cols-3 gap-1 rounded-lg bg-[#e9e9e3] p-1 text-[11px]">
              <button v-for="item in sourceFilterTabs" :key="item.id" class="min-w-0 whitespace-nowrap rounded-md px-1.5 py-1.5 text-center" :class="sourceFilter === item.id ? 'bg-white font-semibold shadow-sm' : 'text-[#777970]'" @click="sourceFilter = item.id">{{ item.label }} {{ item.count }}</button>
            </div>
            <button class="btn btn-primary shrink-0 whitespace-nowrap px-2.5 py-1.5 text-xs" @click="quickOpen = true"><CirclePlus :size="14" /> 快速输入</button>
          </div>
          <div class="relative mb-3">
            <Search :size="14" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[#9a9b93]" />
            <input v-model="query" class="field field-icon" placeholder="搜索来源..." @keyup.enter="loadSources(false)" />
          </div>
          <div class="max-h-[calc(100vh-180px)] space-y-1 overflow-y-auto pr-1 scrollbar-thin">
            <SourceListItem v-for="source in visibleSources" :key="source.id" :source="source" :active="selectedSource?.id === source.id" @select="selectSource(source.id)" />
            <div v-if="!visibleSources.length && !loading" class="rounded-xl border border-dashed border-[#cfcfc8] p-6 text-center text-xs leading-6 text-[#898b82]">没有符合条件的来源。<br />试试发送一条新灵感。</div>
            <div v-if="loading" class="flex items-center justify-center gap-2 py-10 text-xs text-[#777970]"><LoaderCircle :size="15" class="animate-spin" /> 加载中...</div>
          </div>
        </aside>

        <section data-testid="source-detail" class="min-w-0 flex-1 p-4 lg:flex lg:h-[calc(100vh-56px)] lg:flex-col lg:overflow-hidden lg:p-6">
          <div v-if="error" class="mb-3 shrink-0 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">{{ error }}</div>
          <template v-if="selectedSource">
            <header class="mb-3 shrink-0">
              <div class="flex flex-wrap items-start justify-between gap-3">
                <div class="min-w-0">
                  <h2 class="text-[22px] font-semibold leading-8">{{ getSourceTitle(selectedSource) }}</h2>
                  <div class="mt-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 text-[13px] text-[#6f7168]">
                    <div class="flex flex-wrap items-center gap-2">
                      <StatusBadge :status="selectedSource.user_state" :label="{ pending: '待处理', processed: '已处理', discarded: '已废弃' }[selectedSource.user_state] || selectedSource.user_state" />
                      <span class="font-medium text-[#5f6159]">{{ sourceTypeLabel }}</span>
                      <span>·</span>
                      <span>总计 {{ selectedSource.counts.total }}</span>
                      <span class="text-amber-700">待审核 {{ selectedSource.counts.pending }}</span>
                      <span class="text-emerald-700">已归类 {{ selectedSource.counts.classified }}</span>
                      <span class="text-sky-700">未归类 {{ selectedSource.counts.unassigned }}</span>
                      <span class="text-[#777970]">已废弃 {{ selectedSource.counts.discarded }}</span>
                    </div>
                    <span v-if="uploadTimeLabel" class="ml-auto whitespace-nowrap text-xs text-[#85877e]">上传于 {{ uploadTimeLabel }}</span>
                  </div>
                </div>
              </div>
              <p v-if="selectedSource.summary" class="mt-2 line-clamp-2 max-w-4xl text-[14px] leading-6 text-[#585a52]" :title="selectedSource.summary">{{ selectedSource.summary }}</p>
            </header>

            <div class="flex min-h-0 flex-1 flex-col gap-3">
              <section class="flex h-[55vh] shrink-0 flex-col overflow-hidden rounded-xl border border-[#dfe0d9] bg-[#fafaf7] lg:h-[40%]">
                <div class="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[#e8e8e2] px-4 py-3">
                  <div>
                    <div class="text-sm font-semibold text-[#41433c]">来源原文与章节阅读</div>
                    <div class="mt-0.5 text-xs text-[#85877e]">{{ evidenceLabel }} · {{ evidenceDescription }}</div>
                  </div>
                  <div class="flex flex-wrap items-center gap-2">
                    <button v-if="returnNoteId" class="btn btn-primary px-3 py-1.5 text-[13px]" @click="returnToActiveNote">返回刚才的笔记</button>
                    <button v-if="selectedSource.user_state !== 'discarded'" class="btn btn-danger px-3 py-1.5 text-[13px]" :disabled="discarding" title="仅归档来源，不删除原始消息" @click="discardSelectedSource"><Trash2 :size="13" /> {{ discarding ? '废弃中...' : '废弃' }}</button>
                    <a v-if="sourceUrl" :href="sourceUrl" target="_blank" class="btn btn-secondary px-3 py-1.5 text-[13px]"><ExternalLink :size="13" /> 打开原文</a>
                  </div>
                </div>
                <div class="min-h-0 flex-1 overflow-y-auto p-3 scrollbar-thin">
                  <SourceChapterReader ref="sourceReaderRef" :source="selectedSource" :notes="selectedSource.notes || []" :active-note-id="activeNoteId" @open-note="openNoteFromSource" />
                </div>
              </section>

              <section class="flex h-[60vh] shrink-0 flex-col overflow-hidden rounded-xl border border-[#dfe0d9] bg-[#f7f7f4] lg:h-auto lg:min-h-0 lg:flex-1">
                <div class="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-[#e8e8e2] bg-white px-4 py-3">
                  <div class="flex flex-wrap items-center gap-3">
                    <div class="text-[15px] font-semibold">AI 笔记 <span class="ml-1 text-xs font-normal text-[#7f8178]">{{ visibleNotes.length }} 条</span></div>
                    <div data-testid="note-filter-tabs" class="flex flex-wrap gap-1 rounded-lg bg-[#e9e9e3] p-1 text-[13px]">
                      <button v-for="item in filterTabs" :key="item.id" :title="item.description" class="whitespace-nowrap rounded-md px-3 py-1.5" :class="filter === item.id ? 'bg-white font-semibold shadow-sm' : 'text-[#777970]'" @click="filter = item.id">{{ item.label }} {{ item.count }}</button>
                    </div>
                  </div>
                  <div class="flex flex-wrap gap-2">
                    <button class="btn btn-secondary" :disabled="!selectedIds.size" @click="bulk('accept')"><CheckCheck :size="14" /> 批量采纳</button>
                    <button class="btn btn-danger" :disabled="!selectedIds.size" @click="bulk('reject')"><X :size="14" /> 批量废弃</button>
                  </div>
                </div>
                <div ref="notesPanelRef" data-testid="notes-panel" class="min-h-0 flex-1 space-y-3 overflow-y-auto p-3 scrollbar-thin">
                  <NoteCard v-for="note in visibleNotes" :key="note.id" :note="note" :selected="selectedIds.has(note.id)" :active="activeNoteId === note.id" @accept="accept(note)" @reject="(reason) => reject(note, reason)" @link="openLink(note)" @toggle-select="toggleNote(note.id)" @locate="locateNoteOrigin(note)" />
                  <div v-if="!visibleNotes.length && selectedSource.processing_status !== 'failed'" class="rounded-xl border border-dashed border-[#d2d2cb] bg-white p-10 text-center">
                    <FileText :size="25" class="mx-auto mb-3 text-[#a0a198]" />
                    <div class="text-[15px] font-medium">当前没有{{ filterLabel }} AI 笔记</div>
                    <p class="mt-1 text-[13px] text-[#7f8178]">{{ selectedSource.processing_status === 'queued' ? '来源正在等待解析。' : '可以切换到其他来源或调整筛选。' }}</p>
                  </div>
                </div>
              </section>
            </div>
            <div v-if="selectedSource.error_message" class="mt-3 shrink-0 rounded-lg border border-rose-200 bg-rose-50 p-3 text-[13px] leading-6 text-rose-700">{{ selectedSource.error_message }}</div>
          </template>
          <div v-else class="flex h-full min-h-[400px] items-center justify-center rounded-xl border border-dashed border-[#d5d5ce] bg-white text-sm text-[#8a8c82]">选择左侧来源开始审核</div>
        </section>
      </div>
    </div>

    <Modal v-if="quickOpen" title="快速输入" description="发送灵感、视频链接或文章链接。系统会自动归类并创建解析任务。" @close="quickOpen = false">
      <textarea v-model="quickText" class="field min-h-40 resize-y" placeholder="写下灵感，或粘贴视频/文章链接..." />
      <template #footer><button class="btn btn-secondary" @click="quickOpen = false">取消</button><button class="btn btn-primary" :disabled="quickSubmitting || !quickText.trim()" @click="submitQuick">{{ quickSubmitting ? '提交中...' : '提交' }}</button></template>
    </Modal>

    <Modal v-if="linkNote" title="关联主题" description="将 AI 笔记关联到已有主题，或设置为新主题/子主题候选。" @close="linkNote = null">
      <div class="space-y-4">
        <div class="rounded-lg border border-[#e4e4de] bg-[#fafaf7] p-3 text-sm">{{ linkNote.title }}</div>
        <div class="flex flex-wrap gap-2">
          <button class="btn" :class="targetType === 'existing' ? 'btn-primary' : 'btn-secondary'" @click="targetType = 'existing'">已有主题</button>
          <button class="btn" :class="targetType === 'new' ? 'btn-primary' : 'btn-secondary'" @click="targetType = 'new'">新主题</button>
          <button class="btn" :class="targetType === 'subtopic' ? 'btn-primary' : 'btn-secondary'" @click="targetType = 'subtopic'">子主题</button>
        </div>
        <template v-if="targetType === 'existing'">
          <label class="block text-xs text-[#65675f]">选择主题<select v-model="selectedTopicId" class="field mt-1.5"><option value="">请选择</option><option v-for="item in allTopics" :key="item.id" :value="item.id">{{ '　'.repeat(item.depth) }}{{ item.name }}</option></select></label>
        </template>
        <template v-else>
          <label class="block text-xs text-[#65675f]">主题名称<input v-model="newTopicName" class="field mt-1.5" /></label>
          <label v-if="targetType === 'new'" class="block text-xs text-[#65675f]">领域<select v-model="domainId" class="field mt-1.5"><option value="">暂不选择</option><option v-for="item in domains" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
          <label v-if="targetType === 'subtopic'" class="block text-xs text-[#65675f]">父主题<select v-model="parentTopicId" class="field mt-1.5"><option value="">请选择</option><option v-for="item in parentCandidates" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
          <label class="block text-xs text-[#65675f]">建议理由<textarea v-model="proposalReason" class="field mt-1.5 min-h-20" /></label>
        </template>
      </div>
      <template #footer><button class="btn btn-secondary" @click="linkNote = null">取消</button><button class="btn btn-primary" :disabled="saving" @click="submitLink">{{ saving ? '保存中...' : '确认关联' }}</button></template>
    </Modal>


  </AppShell>
</template>
