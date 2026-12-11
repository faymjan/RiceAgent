<template>
  <header class="professional-application-header">
    <div class="professional-application-header__identity">
      <span class="professional-application-header__icon" aria-hidden="true"><slot name="icon" /></span>
      <div>

        <h1>{{ title }}</h1>
        <p>{{ description }}</p>
      </div>
    </div>
    <div class="professional-application-header__status" aria-label="工具与执行状态">
      <slot name="status" />
      <span class="professional-readiness-chip" :class="`professional-readiness-chip--${readinessTone}`">
        <CircleCheck v-if="readinessTone === 'ready'" :size="15" aria-hidden="true" />
        <CircleDot v-else :size="15" aria-hidden="true" />
        {{ readinessTitle }}
      </span>
    </div>
  </header>
</template>

<script setup lang="ts">
import { CircleCheck, CircleDot } from '@lucide/vue'

defineProps<{
  eyebrow: string
  title: string
  description: string
  readinessTitle: string
  readinessTone: 'ready' | 'attention' | 'neutral'
}>()
</script>

<style scoped>
.professional-application-header { align-items: center; border-bottom: 1px solid var(--v2-professional-divider); display: grid; gap: 24px; grid-template-columns: minmax(0, 1fr) auto; min-height: 78px; padding: 5px 2px 13px; }
.professional-application-header__identity { align-items: center; display: flex; gap: 13px; min-width: 0; }
.professional-application-header__icon { align-items: center; background: var(--v2-professional-identity-soft); border: 1px solid var(--v2-professional-identity-border); border-radius: 9px; color: var(--v2-professional-identity); display: inline-flex; flex: 0 0 auto; height: 42px; justify-content: center; position: relative; width: 42px; }
.professional-application-header__icon::after { background: var(--v2-professional-accent); border-radius: 2px; bottom: -1px; content: ''; height: 3px; left: 8px; position: absolute; right: 8px; }
.professional-application-header__eyebrow { color: var(--v2-professional-identity); display: block; font-size: 11px; font-weight: 700; letter-spacing: .075em; line-height: 16px; text-transform: uppercase; }
.professional-application-header h1 { color: var(--v2-professional-title); font-size: 25px; font-weight: 680; letter-spacing: -.02em; line-height: 31px; margin: 0; }
.professional-application-header__identity p { color: var(--v2-professional-text-secondary); font-size: 13px; line-height: 18px; margin: 0; }
.professional-application-header__status { align-items: center; display: flex; gap: 10px; }
.professional-application-header__status :deep(.app-status) { background: var(--v2-professional-status-ready-soft); border-color: var(--v2-professional-status-ready-border); color: var(--v2-professional-status-ready); font-size: 12px; min-height: 30px; padding: 0 10px; }
.professional-readiness-chip { align-items: center; border-left: 1px solid var(--v2-professional-divider-strong); color: var(--v2-professional-readiness-neutral); display: inline-flex; font-size: 12px; font-weight: 650; gap: 6px; min-height: 24px; padding-left: 11px; }
.professional-readiness-chip--ready { color: var(--v2-professional-ready-strong); }
.professional-readiness-chip--attention { color: var(--v2-professional-attention-strong); }
@media (max-width: 1199px) { .professional-application-header { gap: 16px; } }
@media (max-width: 768px) {
  .professional-application-header { align-items: start; gap: 9px; grid-template-columns: minmax(0, 1fr); min-height: 0; padding-bottom: 12px; }
  .professional-application-header__status { flex-wrap: wrap; }
}
@media (max-width: 520px) {
  .professional-application-header__identity { align-items: flex-start; }
  .professional-application-header__icon { height: 38px; width: 38px; }
  .professional-application-header h1 { font-size: 22px; line-height: 28px; }
  .professional-application-header__identity p { font-size: 12px; }
  .professional-application-header__status { gap: 7px; }
  .professional-readiness-chip { padding-left: 8px; }
}
</style>

<style scoped>
.professional-application-header { border-bottom:0; padding:0 2px 4px; min-height:66px; }
.professional-application-header__icon { background:linear-gradient(135deg,#d3f1e8,#e2f3f7); border-color:#b5dcd7; box-shadow:0 1px 0 white inset; }
.professional-application-header__identity p { margin-top:5px; }
.professional-application-header__status { flex-wrap:wrap; justify-content:flex-end; font-size:12px; }
@media(max-width:767px){ .professional-application-header { gap:8px; }.professional-application-header__status { justify-content:flex-start; }.professional-application-header__identity p { display:none; } }
</style>
