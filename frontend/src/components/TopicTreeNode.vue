<script setup lang="ts">
import { ref } from 'vue'
import { ChevronDown, ChevronRight, FolderTree } from 'lucide-vue-next'
import type { TopicItem } from '../api/client'
defineProps<{ topic: TopicItem; activeId?: string; depth?: number }>()
const emit = defineEmits<{ select: [id: string] }>()
const open = ref(true)
</script>

<template>
  <div>
    <button class="flex w-full items-center gap-1.5 rounded-lg px-2 py-2 text-left text-xs transition hover:bg-white/80" :class="activeId === topic.id ? 'bg-white font-semibold shadow-sm' : 'text-[#5f6158]'" :style="{ paddingLeft: `${8 + (depth || 0) * 14}px` }" @click="emit('select', topic.id)">
      <button v-if="topic.children?.length" class="rounded p-0.5 hover:bg-[#e5e5df]" @click.stop="open = !open"><component :is="open ? ChevronDown : ChevronRight" :size="13" /></button>
      <span v-else class="w-[17px]" />
      <FolderTree :size="13" class="shrink-0 text-[#8b8d83]" />
      <span class="truncate">{{ topic.name }}</span>
      <span v-if="topic.note_count" class="ml-auto rounded-full bg-[#e9e9e3] px-1.5 text-[10px]">{{ topic.note_count }}</span>
    </button>
    <div v-if="open && topic.children?.length">
      <TopicTreeNode v-for="child in topic.children" :key="child.id" :topic="child" :active-id="activeId" :depth="(depth || 0) + 1" @select="emit('select', $event)" />
    </div>
  </div>
</template>
