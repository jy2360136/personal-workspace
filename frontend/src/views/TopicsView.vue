<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { FlaskConical, LoaderCircle, Plus, Search } from 'lucide-vue-next'
import { api, type TopicItem } from '../api/client'
import AppShell from '../components/AppShell.vue'
import Modal from '../components/Modal.vue'
import NoteCard from '../components/NoteCard.vue'
import StatusBadge from '../components/StatusBadge.vue'
import TopicTreeNode from '../components/TopicTreeNode.vue'

const route = useRoute()
const router = useRouter()
const tree = ref<TopicItem[]>([])
const current = ref<TopicItem | null>(null)
const loading = ref(true)
const error = ref('')
const notice = ref('')
const query = ref('')
const tab = ref<'notes' | 'evidence'>('notes')
const topicModalOpen = ref(false)
const researchModalOpen = ref(false)
const submitting = ref(false)
const topicForm = ref({ name: '', parent_id: '', description: '' })
const researchForm = ref({ question: '', scope: '' })

function filterTree(items: TopicItem[]): TopicItem[] {
  const keyword = query.value.trim().toLowerCase()
  if (!keyword) return items
  return items.flatMap((item) => {
    const children = filterTree(item.children || [])
    if (item.name.toLowerCase().includes(keyword)) return [item]
    return children.length ? [{ ...item, children }] : []
  })
}

const visibleTree = computed(() => filterTree(tree.value))
const allTopics = computed(() => {
  const flatten = (items: TopicItem[], depth = 0): Array<TopicItem & { depth: number }> => items.flatMap((item) => [{ ...item, depth }, ...flatten(item.children || [], depth + 1)])
  return flatten(tree.value)
})
const parentCandidates = computed(() => allTopics.value.filter((item) => item.node_type === 'topic'))

async function loadTree() {
  loading.value = true
  error.value = ''
  try {
    const { data } = await api.get('/topics/tree')
    tree.value = data
    const wanted = (route.params.id as string) || tree.value[0]?.id
    if (wanted) await selectTopic(wanted)
    else current.value = null
  } catch (err: any) {
    error.value = err.response?.data?.detail || '加载主题树失败'
  } finally {
    loading.value = false
  }
}

async function selectTopic(id: string) {
  if (route.params.id !== id) router.replace('/topics/' + id)
  loading.value = true
  error.value = ''
  try {
    const { data } = await api.get('/topics/' + id)
    current.value = data
    tab.value = 'notes'
  } catch (err: any) {
    error.value = err.response?.data?.detail || '加载主题失败'
  } finally {
    loading.value = false
  }
}

function openTopicModal(parentId = '') {
  topicForm.value = { name: '', parent_id: parentId, description: '' }
  topicModalOpen.value = true
}

async function createTopic() {
  if (!topicForm.value.name.trim()) return
  submitting.value = true
  error.value = ''
  try {
    const { data } = await api.post('/topics', {
      name: topicForm.value.name.trim(),
      parent_id: topicForm.value.parent_id || null,
      description: topicForm.value.description.trim(),
    })
    const wasSubtopic = Boolean(topicForm.value.parent_id)
    topicModalOpen.value = false
    await loadTree()
    await selectTopic(data.id)
    notice.value = wasSubtopic ? '子主题已创建' : '主题已创建'
  } catch (err: any) {
    error.value = err.response?.data?.detail || '创建主题失败'
  } finally {
    submitting.value = false
  }
}

function openResearch() {
  if (!current.value) return
  researchForm.value = {
    question: current.value.scope || '围绕“' + current.value.name + '”继续研究',
    scope: current.value.scope || '',
  }
  researchModalOpen.value = true
}

async function submitResearch() {
  if (!current.value || !researchForm.value.question.trim()) return
  submitting.value = true
  error.value = ''
  try {
    await api.post('/topics/' + current.value.id + '/research', {
      question: researchForm.value.question.trim(),
      scope: researchForm.value.scope.trim() || 'topic',
    })
    researchModalOpen.value = false
    notice.value = '研究任务已进入队列。家里电脑启动 Agent 后会自动领取。'
  } catch (err: any) {
    error.value = err.response?.data?.detail || '创建研究任务失败'
  } finally {
    submitting.value = false
  }
}

onMounted(loadTree)
watch(() => route.params.id, (id) => { if (id && String(id) !== current.value?.id) selectTopic(String(id)) })
</script>

<template>
  <AppShell>
    <div class="flex min-h-[calc(100vh-56px)] flex-col pb-16 lg:flex-row lg:pb-0">
      <aside class="w-full border-b border-[#e4e4de] bg-[#f1f1ed] p-3 lg:w-72 lg:shrink-0 lg:border-b-0 lg:border-r">
        <div class="mb-3 flex items-center justify-between">
          <div class="text-sm font-semibold">主题树</div>
          <button class="btn btn-secondary px-2 py-1 text-xs" @click="openTopicModal()"><Plus :size="13" /> 新建</button>
        </div>
        <div class="relative mb-3"><Search :size="14" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[#9a9b93]" /><input v-model="query" class="field field-icon" placeholder="搜索主题..." /></div>
        <div class="max-h-[calc(100vh-250px)] space-y-0.5 overflow-y-auto scrollbar-thin">
          <TopicTreeNode v-for="topic in visibleTree" :key="topic.id" :topic="topic" :active-id="current?.id" @select="selectTopic" />
          <div v-if="!visibleTree.length && !loading" class="rounded-xl border border-dashed border-[#d0d0c9] p-6 text-center text-xs leading-6 text-[#8c8e84]">{{ query ? '没有匹配的主题。' : '还没有主题。' }}<br v-if="!query" />先在收集箱采纳并关联 AI 笔记。</div>
        </div>
      </aside>

      <main class="min-w-0 flex-1 overflow-y-auto p-4 lg:h-[calc(100vh-56px)] lg:p-6 scrollbar-thin">
        <div v-if="error" class="mb-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">{{ error }}</div>
        <div v-if="notice" class="mb-4 flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-700"><span>{{ notice }}</span><button class="font-semibold" @click="notice = ''">关闭</button></div>
        <div v-if="loading" class="flex items-center gap-2 py-20 text-sm text-[#777970]"><LoaderCircle :size="16" class="animate-spin" /> 加载主题...</div>
        <template v-else-if="current">
          <header class="mb-5">
            <div class="flex flex-wrap items-start justify-between gap-4">
              <div class="min-w-0">
                <div class="flex flex-wrap items-center gap-3">
                  <h1 class="text-2xl font-semibold leading-9">{{ current.name }}</h1>
                  <StatusBadge :status="current.status" :label="{ active: '进行中', paused: '已暂停', completed: '已完成', archived: '已归档' }[current.status] || current.status" />
                </div>
                <p class="mt-2 max-w-3xl text-sm leading-7 text-[#66685f]">{{ current.description || '暂无主题描述' }}</p>
              </div>
              <div class="flex flex-wrap gap-2"><button class="btn btn-primary" @click="openResearch"><FlaskConical :size="14" /> 开始研究</button></div>
            </div>
          </header>

          <div class="mb-4 flex flex-wrap gap-1 rounded-lg bg-[#eaeae4] p-1 text-xs">
            <button v-for="item in [{id:'notes',label:'AI笔记'},{id:'evidence',label:'证据'}]" :key="item.id" class="whitespace-nowrap rounded-md px-3 py-1.5" :class="tab === item.id ? 'bg-white font-semibold shadow-sm' : 'text-[#777970]'" @click="tab = item.id as any">{{ item.label }}</button>
          </div>

          <template v-if="tab === 'notes'">
            <div class="space-y-3"><NoteCard v-for="note in current.notes || []" :key="note.id" :note="note" readonly /><div v-if="!current.notes?.length" class="rounded-xl border border-dashed border-[#d2d2cb] bg-white p-10 text-center text-sm text-[#8a8c82]">暂无已采纳 AI 笔记</div></div>
          </template>
          <template v-else>
            <div v-if="current.evidence?.length" class="space-y-3"><div v-for="item in current.evidence" :key="String(item.id)" class="panel p-4"><div class="text-sm font-semibold">{{ item.title }}</div><p class="mt-2 text-xs leading-6 text-[#66685f]">{{ item.content }}</p></div></div>
            <div v-else class="rounded-xl border border-dashed border-[#d2d2cb] bg-white p-10 text-center text-sm text-[#8a8c82]">暂无证据。完成研究后，待核验证据会显示在这里。</div>
          </template>
        </template>
        <div v-else class="flex min-h-[400px] items-center justify-center rounded-xl border border-dashed border-[#d5d5ce] bg-white text-sm text-[#8a8c82]">选择一个主题</div>
      </main>
    </div>

    <Modal v-if="topicModalOpen" :title="topicForm.parent_id ? '新建子主题' : '新建主题'" description="主题由你亲自命名，AI 只负责提供候选。" @close="topicModalOpen = false">
      <div class="space-y-4">
        <label class="block text-xs text-[#65675f]">名称<input v-model="topicForm.name" class="field mt-1.5" placeholder="例如：AI 时代的个人学习" /></label>
        <label class="block text-xs text-[#65675f]">父主题<select v-model="topicForm.parent_id" class="field mt-1.5"><option value="">不设父主题（创建 Topic）</option><option v-for="item in parentCandidates" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
        <label class="block text-xs text-[#65675f]">说明<textarea v-model="topicForm.description" class="field mt-1.5 min-h-24" placeholder="这个主题想解决什么问题？"></textarea></label>
      </div>
      <template #footer><button class="btn btn-secondary" @click="topicModalOpen = false">取消</button><button class="btn btn-primary" :disabled="submitting || !topicForm.name.trim()" @click="createTopic">{{ submitting ? '创建中...' : '创建' }}</button></template>
    </Modal>

    <Modal v-if="researchModalOpen" title="开始研究" description="创建研究任务。家里电脑的 Local Agent 启动后会领取并回写证据。" @close="researchModalOpen = false">
      <div class="space-y-4">
        <label class="block text-xs text-[#65675f]">本次研究问题<textarea v-model="researchForm.question" class="field mt-1.5 min-h-28" /></label>
        <label class="block text-xs text-[#65675f]">研究范围<textarea v-model="researchForm.scope" class="field mt-1.5 min-h-20" placeholder="可选：限定时间、地域、来源或反方观点" /></label>
      </div>
      <template #footer><button class="btn btn-secondary" @click="researchModalOpen = false">取消</button><button class="btn btn-primary" :disabled="submitting || !researchForm.question.trim()" @click="submitResearch">{{ submitting ? '提交中...' : '创建任务' }}</button></template>
    </Modal>
  </AppShell>
</template>
