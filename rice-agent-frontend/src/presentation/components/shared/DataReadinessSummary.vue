<template>
  <section class="data-readiness" :class="`data-readiness--${tone}`" aria-labelledby="data-readiness-title">
    <div>
      <span class="data-readiness__eyebrow">数据准备度</span>
      <h2 id="data-readiness-title">{{ title }}</h2>
      <p v-if="description">{{ description }}</p>
    </div>
    <ul v-if="items.length" aria-label="当前数据条件">
      <li v-for="item in items" :key="item.label"><span>{{ item.label }}</span><strong>{{ item.value }}</strong></li>
    </ul>
  </section>
</template>
<script setup lang="ts">
export interface DataReadinessItem { label: string; value: string }
withDefaults(defineProps<{ title: string; description?: string; tone?: 'ready' | 'attention' | 'neutral'; items?: DataReadinessItem[] }>(), { description: '', tone: 'neutral', items: () => [] })
</script>
<style scoped>
.data-readiness { background: var(--v2-color-navigation-surface); border: var(--v2-border-subtle); border-left: 4px solid var(--app-color-border-strong); border-radius: var(--v2-radius-control); display: grid; gap: var(--app-space-4); padding: var(--v2-space-4); }
.data-readiness--ready { background: var(--v2-color-state-success-soft); border-left-color: var(--app-color-success); }
.data-readiness--attention { background: var(--v2-color-state-warning-soft); border-left-color: var(--app-color-warning); }
.data-readiness__eyebrow { color: var(--app-color-text-muted); font-size: var(--app-type-label-size); font-weight: 650; }
.data-readiness h2 { font: var(--v2-type-group-title); margin: var(--app-space-1) 0 0; }
.data-readiness p { color: var(--app-color-text-secondary); margin: var(--app-space-1) 0 0; }
.data-readiness ul { display: flex; flex-wrap: wrap; gap: var(--app-space-3) var(--app-space-6); list-style: none; margin: 0; padding: 0; }
.data-readiness li { display: grid; gap: var(--app-space-1); }
.data-readiness li span { color: var(--app-color-text-muted); font-size: var(--app-type-caption-size); }
.data-readiness li strong { font-size: var(--app-type-label-size); }
@media (max-width: 767px) { .data-readiness ul { display: grid; gap: var(--app-space-3); grid-template-columns: 1fr 1fr; } }
</style>
