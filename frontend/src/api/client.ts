import axios from 'axios'

export const api = axios.create({
  baseURL: '/api',
  withCredentials: true,
  timeout: 30000,
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && window.location.pathname !== '/login') {
      window.location.href = '/login'
    }
    return Promise.reject(error)
  },
)

export function getSourceTitle(source: Pick<SourceItem, 'title' | 'messages'>): string {
  const firstMessage = source.messages?.[0]?.content || ''
  const bracketed = firstMessage.match(/[【\[]([^】\]]+)[】\]]/)
  if (bracketed?.[1]) {
    return bracketed[1]
      .replace(/^[【\[]+/, '')
      .replace(/[】\]]+$/, '')
      .replace(/\s*[-—]\s*(哔哩哔哩|bilibili).*$/i, '')
      .trim()
  }
  return source.title
    .replace(/^视频学习\s*[-—]\s*bilibili\s*[-—]\s*/i, '')
    .replace(/^文章处理\s*[-—]\s*/, '')
    .trim() || source.title
}

export function getSourceUrl(source: Pick<SourceItem, 'url' | 'messages'>): string {
  if (source.url) return source.url
  const messageText = (source.messages || []).map((item) => item.content).join(' ')
  return messageText.match(/https?:\/\/[^\s<>()\[\]{}]+/)?.[0] || ''
}

export type SourceCounts = { total: number; pending: number; accepted: number; rejected: number; discarded: number; classified: number; unassigned: number }
export type AiNote = {
  id: string
  source_id: string
  title: string
  content: string
  original_excerpt: string
  source_location: string
  content_form: 'conclusion' | 'question' | string
  origin_type: string
  answer_basis: string
  confidence: string
  deepening_text: string
  section_id?: string | null
  anchor_quote: string
  anchor_prefix: string
  anchor_suffix: string
  anchor_start?: number | null
  anchor_end?: number | null
  review_status: 'pending' | 'accepted' | 'rejected' | string
  topic_status: string
  primary_topic_id?: string | null
  topics: Array<{ id: string; name: string; relation_type: string }>
  created_at: string
  updated_at: string
}
export type SourceSection = {
  id: string
  ordinal: number
  title: string
  summary: string
  start_offset: number
  end_offset: number
}
export type SourceItem = {
  id: string
  title: string
  source_type: string
  url: string
  platform: string
  summary: string
  transcript_text?: string
  processing_status: string
  processing_stage: string
  user_state: 'pending' | 'processed' | 'discarded' | string
  progress: number
  error_message: string
  counts: SourceCounts
  processed: number
  created_at: string
  updated_at: string
  messages: Array<{ id: string; content: string; input_type: string; received_at: string }>
  sections?: SourceSection[]
  notes?: AiNote[]
}
export type TopicItem = {
  id: string
  domain_id?: string | null
  domain_name: string
  parent_id?: string | null
  name: string
  node_type: string
  description: string
  scope: string
  status: string
  note_count: number
  children?: TopicItem[]
  notes?: AiNote[]
  evidence?: Array<Record<string, unknown>>
}
