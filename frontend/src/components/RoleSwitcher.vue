<script setup lang="ts">
import Icon from './Icon.vue'

const props = defineProps<{ modelValue: string }>()
const emit = defineEmits(['update:modelValue'])

const options = [
  { value: 'project_manager', label: '项目经理', icon: 'briefcase' },
  { value: 'student', label: '大学生', icon: 'graduation' },
]
</script>

<template>
  <div class="inline-flex items-center p-1 rounded-full bg-white ring-1 ring-black/[0.07] shadow-card">
    <button
      v-for="o in options"
      :key="o.value"
      @click="emit('update:modelValue', o.value)"
      :class="[
        'flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-[13px] font-medium transition-all duration-300 cursor-pointer',
        modelValue === o.value
          ? 'bg-gradient-to-r from-brand-600 to-violet-600 text-white shadow-glow'
          : 'text-ink-mute hover:text-ink',
      ]"
    >
      <Icon :name="o.icon" :size="14" />
      {{ o.label }}
    </button>
  </div>
</template>
