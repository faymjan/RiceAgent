<template>
  <EntryExperienceShell>
    <section class="session-restoring" role="status" aria-live="polite" aria-busy="true">
      <span class="session-restoring__indicator" aria-hidden="true"><LoaderCircle :size="22" /></span>
      <p class="session-restoring__eyebrow">安全验证</p>
      <h1>正在验证登录状态</h1>
      <p class="session-restoring__description">正在确认当前会话与账号权限，请稍候。</p>
      <div class="session-restoring__progress" aria-hidden="true"><span /></div>
    </section>
  </EntryExperienceShell>
</template>

<script setup lang="ts">
import { LoaderCircle } from '@lucide/vue'
import EntryExperienceShell from '@/presentation/components/entry/EntryExperienceShell.vue'
</script>

<style scoped>
.session-restoring { margin: 0 auto; max-width: 430px; }
.session-restoring__indicator { align-items: center; background: var(--v2-color-brand-soft); border-radius: var(--v2-radius-control); color: var(--v2-color-brand-active); display: inline-flex; height: 48px; justify-content: center; width: 48px; }
.session-restoring__indicator svg { animation: entry-spin 1.1s linear infinite; }
.session-restoring__eyebrow { color: var(--v2-entry-accent-text); font: var(--v2-type-label); letter-spacing: .08em; margin: var(--v2-space-6) 0 var(--v2-space-2); }
.session-restoring h1 { color: var(--v2-entry-title); font: var(--v2-type-page-title); margin: 0; }
.session-restoring__description { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: var(--v2-space-3) 0 0; }
.session-restoring__progress { background: var(--v2-color-bg-surface-hover); border-radius: var(--v2-radius-pill); height: 4px; margin-top: var(--v2-space-8); overflow: hidden; width: 100%; }
.session-restoring__progress span { animation: entry-progress 1.4s ease-in-out infinite; background: var(--v2-color-brand-primary); border-radius: inherit; display: block; height: 100%; width: 42%; }
@keyframes entry-spin { to { transform: rotate(360deg); } }
@keyframes entry-progress { 0% { transform: translateX(-110%); } 100% { transform: translateX(340%); } }
@media (prefers-reduced-motion: reduce) { .session-restoring__indicator svg, .session-restoring__progress span { animation: none; } .session-restoring__progress span { width: 36%; } }
</style>
