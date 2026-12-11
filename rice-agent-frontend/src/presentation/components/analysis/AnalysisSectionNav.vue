<template>
  <nav class="analysis-section-nav" aria-label="分析分区">
    <RouterLink :to="{ name: ROUTE_NAMES.tasks }">进行中与历史</RouterLink>
    <RouterLink :to="{ name: ROUTE_NAMES.results }">已完成成果</RouterLink>
    <RouterLink v-if="canCreate" :to="{ name: ROUTE_NAMES.expert }">新建分析</RouterLink>
  </nav>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { ROUTE_NAMES } from '@/router/routeNames'
import { useAuthStore } from '@/stores/auth'
const authStore = useAuthStore()
const canCreate = computed(() => authStore.capabilities?.can_create_algorithm_tasks === true)
</script>

<style scoped>
.analysis-section-nav { display: flex; gap: var(--v2-space-1); overflow-x: auto; }
.analysis-section-nav a { border: 1px solid transparent; border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); flex: 0 0 auto; font: var(--v2-type-label); padding: var(--v2-space-2) var(--v2-space-4); text-decoration: none; }
.analysis-section-nav a:hover { background: var(--v2-color-bg-surface-secondary); }
.analysis-section-nav a:focus-visible { outline: var(--app-focus-outline); outline-offset: calc(var(--v2-focus-offset) * -1); }
.analysis-section-nav a.router-link-active { background: var(--v2-color-interactive-surface); border-color: var(--v2-color-border-strong); box-shadow: inset 0 -3px 0 var(--v2-color-brand-primary); color: var(--v2-color-brand-active); }
</style>
