<template>
  <main class="entry-shell" :class="`entry-shell--${tone}`">
    <div class="entry-shell__frame">
      <aside class="entry-shell__identity" aria-label="Rice Agent 产品信息">
        <div class="entry-shell__brand">
          <span class="entry-shell__mark" aria-hidden="true">稻</span>
          <div>
            <strong>Rice Agent</strong>
            <span>水稻智慧生产智能体</span>
          </div>
        </div>

        <div class="entry-shell__continuity">
          <p class="entry-shell__eyebrow">受控生产工作空间</p>
          <h2>从一个清晰入口，继续你的生产工作流</h2>
          <p>身份、组织范围与可用功能由服务端会话统一验证，并在进入后按当前账号加载。</p>
        </div>

        <dl class="entry-shell__map" aria-label="产品工作区组成">
          <div><dt>智能助手</dt><dd>生产协作入口</dd></div>
          <div><dt>生产上下文</dt><dd>田块与生产季</dd></div>
          <div><dt>专业工具</dt><dd>按权限开放</dd></div>
        </dl>

        <p class="entry-shell__trust"><ShieldCheck :size="16" aria-hidden="true" /> 受控会话 · 权限边界清晰</p>
      </aside>

      <section class="entry-shell__content">
        <slot />
      </section>
    </div>
  </main>
</template>

<script setup lang="ts">
import { ShieldCheck } from '@lucide/vue'

withDefaults(defineProps<{ tone?: 'default' | 'attention' | 'error' }>(), { tone: 'default' })
</script>

<style scoped>
.entry-shell {
  --entry-accent: var(--v2-color-brand-primary);
  background:
    linear-gradient(90deg, var(--v2-entry-grid-line) 1px, transparent 1px),
    linear-gradient(var(--v2-entry-grid-line) 1px, transparent 1px),
    var(--v2-color-workspace-business);
  background-size: 32px 32px;
  color: var(--v2-color-text-primary);
  display: grid;
  min-height: 100dvh;
  padding: max(var(--v2-space-8), env(safe-area-inset-top)) max(var(--v2-space-6), env(safe-area-inset-right)) max(var(--v2-space-8), env(safe-area-inset-bottom)) max(var(--v2-space-6), env(safe-area-inset-left));
  place-items: center;
}

.entry-shell--attention { --entry-accent: var(--v2-color-state-warning); }
.entry-shell--error { --entry-accent: var(--v2-color-state-danger); }

.entry-shell__frame {
  background: var(--v2-color-section-surface);
  border: 1px solid var(--v2-color-border-subtle);
  border-radius: var(--v2-radius-overlay);
  box-shadow: var(--v2-shadow-overlay);
  display: grid;
  grid-template-columns: minmax(0, .92fr) minmax(420px, 1.08fr);
  min-height: 570px;
  overflow: hidden;
  width: min(1040px, 100%);
}

.entry-shell__identity {
  background: var(--v2-entry-identity-surface);
  border-right: 1px solid var(--v2-color-border-subtle);
  display: flex;
  flex-direction: column;
  padding: var(--v2-space-10);
}

.entry-shell__brand { align-items: center; display: flex; gap: var(--v2-space-3); }
.entry-shell__mark {
  align-items: center;
  background: var(--v2-color-brand-primary);
  border-radius: var(--v2-radius-control);
  color: var(--v2-color-text-on-brand);
  display: inline-flex;
  flex: 0 0 44px;
  font-size: var(--v2-type-section-title-size);
  font-weight: 700;
  height: 44px;
  justify-content: center;
}
.entry-shell__brand > div { display: grid; gap: 1px; }
.entry-shell__brand strong { color: var(--v2-entry-identity); font-size: var(--v2-type-group-title-size); letter-spacing: .015em; line-height: var(--v2-type-group-title-line-height); }
.entry-shell__brand span:last-child { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }

.entry-shell__continuity { margin-top: 82px; }
.entry-shell__eyebrow { color: var(--v2-entry-accent-text); font: var(--v2-type-label); letter-spacing: .08em; margin: 0 0 var(--v2-space-3); }
.entry-shell__continuity h2 { color: var(--v2-entry-title); font: var(--v2-type-page-title); margin: 0; max-width: 12em; }
.entry-shell__continuity > p:last-child { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: var(--v2-space-4) 0 0; max-width: 34ch; }

.entry-shell__map { display: grid; gap: var(--v2-space-2); margin: var(--v2-space-8) 0 0; }
.entry-shell__map div { align-items: center; border-top: 1px solid var(--v2-entry-divider); display: flex; justify-content: space-between; padding-top: var(--v2-space-2); }
.entry-shell__map dt { color: var(--v2-entry-identity); font: var(--v2-type-label); }
.entry-shell__map dd { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); margin: 0; }
.entry-shell__trust { align-items: center; color: var(--v2-color-text-secondary); display: flex; font: var(--v2-type-caption); gap: var(--v2-space-2); margin: auto 0 0; }
.entry-shell__trust svg { color: var(--entry-accent); }

.entry-shell__content { align-items: center; display: flex; min-width: 0; padding: clamp(40px, 6vw, 72px); }
.entry-shell__content > :deep(*) { width: 100%; }

@media (max-width: 767px) {
  .entry-shell {
    align-items: start;
    background: var(--v2-color-workspace-business);
    min-height: 100dvh;
    padding: max(var(--v2-space-6), env(safe-area-inset-top)) max(var(--v2-space-5), env(safe-area-inset-right)) max(var(--v2-space-6), env(safe-area-inset-bottom)) max(var(--v2-space-5), env(safe-area-inset-left));
  }
  .entry-shell__frame { border: 0; border-radius: 0; box-shadow: none; display: flex; flex-direction: column; min-height: auto; overflow: visible; }
  .entry-shell__identity { background: transparent; border: 0; padding: 0 0 var(--v2-space-6); }
  .entry-shell__mark { flex-basis: 40px; height: 40px; }
  .entry-shell__continuity, .entry-shell__map, .entry-shell__trust { display: none; }
  .entry-shell__content { border-top: 1px solid var(--v2-color-border-subtle); display: block; padding: var(--v2-space-6) 0 0; }
}

@media (prefers-reduced-motion: reduce) {
  .entry-shell *, .entry-shell *::before, .entry-shell *::after { scroll-behavior: auto !important; transition-duration: 1ms !important; }
}
</style>
