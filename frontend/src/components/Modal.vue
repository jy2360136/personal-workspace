<script setup lang="ts">
defineProps<{ title: string; description?: string }>()
const emit = defineEmits<{ close: [] }>()
</script>

<template>
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/25 p-4" @click.self="emit('close')">
    <div class="panel w-full max-w-lg overflow-hidden shadow-xl">
      <div class="border-b border-[#ecece7] px-5 py-4">
        <h2 class="text-base font-semibold">{{ title }}</h2>
        <p v-if="description" class="mt-1 text-xs text-[#777970]">{{ description }}</p>
      </div>
      <div class="max-h-[70vh] overflow-y-auto p-5 scrollbar-thin"><slot /></div>
      <div v-if="$slots.footer" class="flex justify-end gap-2 border-t border-[#ecece7] bg-[#fafaf7] px-5 py-3"><slot name="footer" /></div>
    </div>
  </div>
</template>
