<template>
  <EntryExperienceShell tone="attention">
    <section class="access-denied" role="status">
      <span class="access-denied__icon" aria-hidden="true"><ShieldX :size="24" /></span>
      <p class="access-denied__eyebrow">访问受限</p>
      <h1>暂无访问权限</h1>
      <p>当前账号无权访问此内容。你仍可以返回智能助手，继续使用已获授权的功能。</p>
      <AppButton class="access-denied__action" size="large" @click="router.push({ name: ROUTE_NAMES.assistant })">返回智能助手</AppButton>
    </section>
  </EntryExperienceShell>
</template>

<script setup lang="ts">
import { ShieldX } from '@lucide/vue'
import { useRouter } from 'vue-router'
import { AppButton } from '@/design'
import EntryExperienceShell from '@/presentation/components/entry/EntryExperienceShell.vue'
import { ROUTE_NAMES } from '@/router/routeNames'
const router = useRouter()
</script>

<style scoped>
.access-denied { margin: 0 auto; max-width: 430px; }
.access-denied__icon { align-items: center; background: var(--v2-color-state-warning-soft); border: 1px solid var(--v2-entry-attention-border); border-radius: var(--v2-radius-control); color: var(--v2-color-state-warning); display: inline-flex; height: 52px; justify-content: center; width: 52px; }
.access-denied__eyebrow { color: var(--v2-entry-attention-text); font: var(--v2-type-label); letter-spacing: .08em; margin: var(--v2-space-6) 0 var(--v2-space-2); }
.access-denied h1 { color: var(--v2-entry-title); font: var(--v2-type-page-title); margin: 0; }
.access-denied > p:last-of-type { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: var(--v2-space-3) 0 0; }
.access-denied__action { margin-top: var(--v2-space-7); }
@media (max-width: 767px) { .access-denied__action { width: 100%; } }
</style>
