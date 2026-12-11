<template>
  <section class="professional-workbench-section" :class="{ 'professional-workbench-section--subtle': surface === 'subtle' }" :aria-labelledby="headingId">
    <div class="professional-workbench-section__heading">
      <span class="professional-workbench-section__index">{{ index }}</span>
      <div><h2 :id="headingId">{{ title }}</h2><p>{{ description }}</p></div>
    </div>
    <slot />
  </section>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ headingId: string; index: string; title: string; description: string; surface?: 'default' | 'subtle' }>(), { surface: 'default' })
</script>

<style scoped>
.professional-workbench-section { display: grid; gap: 12px; padding: 15px 20px; scroll-margin-top: 76px; }
.professional-workbench-section + .professional-workbench-section { border-top: 1px solid var(--v2-professional-divider); }
.professional-workbench-section--subtle { background: var(--v2-professional-surface-subtle); }
.professional-workbench-section__heading { align-items: flex-start; display: flex; gap: 10px; }
.professional-workbench-section__index { color: var(--v2-professional-accent); flex: 0 0 26px; font: 720 12px/22px var(--v2-font-family-mono); letter-spacing: .035em; }
.professional-workbench-section__heading h2 { color: var(--v2-professional-heading); font-size: 17px; font-weight: 680; line-height: 22px; margin: 0; }
.professional-workbench-section__heading p { color: var(--v2-professional-text-muted); font-size: 12px; line-height: 17px; margin: 1px 0 0; }
@media (max-width: 1199px) { .professional-workbench-section { padding-inline: 18px; } }
@media (max-width: 768px) { .professional-workbench-section { padding: 15px 16px; scroll-margin-top: calc(var(--v2-top-context-height) + 8px); } }
@media (max-width: 520px) {
  .professional-workbench-section { gap: 13px; padding: 15px 14px; }
  .professional-workbench-section__heading { gap: 8px; }
  .professional-workbench-section__index { flex-basis: 24px; }
}
</style>
