<template><AppStatus :state="state">{{ loading ? '正在检查服务' : availability?.message || '暂不可用' }}</AppStatus></template>
<script setup lang="ts">
import { computed } from 'vue'; import { AppStatus } from '@/design'; import type { ExpertToolAvailability } from '@/domain/expert'
const props = defineProps<{ loading?: boolean; availability?: ExpertToolAvailability | null }>(); const state = computed(() => props.loading ? 'neutral' : props.availability?.available ? 'success' : 'error')
</script>
