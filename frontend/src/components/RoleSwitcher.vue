<script setup lang="ts">
import { Briefcase, GraduationCap } from 'lucide-vue-next'

const props = defineProps<{ modelValue: string }>()
const emit = defineEmits(['update:modelValue'])

const options = [
  { value: 'project_manager', label: '项目经理', icon: Briefcase },
  { value: 'student', label: '大学生', icon: GraduationCap },
]
</script>

<template>
  <div class="inline-flex p-1 rounded-full glass-strong shadow-sm">
    <button
      v-for="o in options"
      :key="o.value"
      @click="emit('update:modelValue', o.value)"
      :class="[
        'flex items-center gap-1.5 px-4 py-1.5 rounded-full text-sm font-medium transition-all duration-200',
        modelValue === o.value
          ? 'bg-brand-600 text-white shadow-md'
          : 'text-slate-500 hover:text-slate-700',
      ]"
    >
      <component :is="o.icon" :size="16" />
      {{ o.label }}
    </button>
  </div>
</template>
