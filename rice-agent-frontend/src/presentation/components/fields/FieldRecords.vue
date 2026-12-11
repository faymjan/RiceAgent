<template>
  <div class="field-records">
    <header>
      <div>
        <h2>生产记录</h2>
        <p>农事记录与施肥记录按真实日期聚合展示。</p>
      </div>
      <div>
        <AppButton
          v-if="canManageOperations"
          size="small"
          variant="secondary"
          @click="activeAction = 'operation'"
          >管理农事记录</AppButton
        ><AppButton
          v-if="canManageFertilizer"
          size="small"
          variant="secondary"
          @click="activeAction = 'fertilizer'"
          >管理施肥记录</AppButton
        ><AppButton size="small" variant="secondary" @click="emit('retry')"
          >重试</AppButton
        >
      </div>
    </header>
    <AppAlert v-if="error" tone="error" title="生产记录暂时无法加载"><span role="alert">{{
      error
    }}</span></AppAlert
    ><AppEmptyState
      v-if="!records.length"
      title="还没有生产记录"
      description="当前田块暂无已登记的农事或施肥记录。"
    />
    <ol v-else class="field-records__timeline">
      <li v-for="record in records" :key="record.recordKey">
        <span
          :class="`field-records__dot--${record.kind}`"
          aria-hidden="true"
        /><article
          ><header>
            <div>
              <AppBadge tone="neutral">{{ record.kindLabel }}</AppBadge>
              <h3>{{ record.title }}</h3>
            </div>
            <time :datetime="record.date">{{ formatDate(record.date) }}</time>
          </header>
          <p>
            {{ record.detail
            }}<template v-if="record.unitText">
              · {{ record.unitText }}</template
            >
          </p></article
        >
      </li>
    </ol>
    <AppDrawer
      :open="Boolean(activeAction)"
      :title="activeAction === 'operation' ? '管理农事记录' : '管理施肥记录'"
      @close="activeAction = null"
      ><AppAlert tone="info" title="当前田块操作"
        >读写能力使用既有授权
        API；请确认当前田块范围后操作。自动验收不会提交、编辑或删除真实记录。</AppAlert
      ><FarmOperations
        v-if="activeAction === 'operation'"
        :scope-filters="scopeFilters" /><FertilizerRecords
        v-if="activeAction === 'fertilizer'"
        :scope-filters="scopeFilters"
    /></AppDrawer>
  </div>
</template>
<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from "vue";
import {
  AppAlert,
  AppBadge,
  AppButton,
  AppDrawer,
  AppEmptyState,
} from "@/design";
import type { ProductionRecordPresentation } from "@/domain/farm";
const props = defineProps<{
  records: ProductionRecordPresentation[];
  error?: string;
  farmId: string;
  fieldId: string;
  seasonId?: string;
  canManageOperations: boolean;
  canManageFertilizer: boolean;
}>();
const emit = defineEmits<{ (event: "retry"): void }>();
const activeAction = ref<"operation" | "fertilizer" | null>(null);
const scopeFilters = computed(() => ({
  farm_id: props.farmId,
  field_id: props.fieldId,
  season_id: props.seasonId || undefined,
}));
const FarmOperations = defineAsyncComponent(
  () => import("@/components/rice-agent/FarmOperationRecordsPanel.vue"),
);
const FertilizerRecords = defineAsyncComponent(
  () => import("@/components/rice-agent/FertilizerRecordsPanel.vue"),
);
function formatDate(value: string) {
  return value ? value.slice(0, 10) : "日期未登记";
}
</script>
<style scoped>
.field-records {
  display: grid;
  gap: var(--app-space-6);
}
.field-records > header,
.field-records > header > div:last-child,
.field-records__timeline article > header {
  align-items: flex-start;
  display: flex;
  gap: var(--app-space-3);
  justify-content: space-between;
}
.field-records > header > div:last-child {
  flex-wrap: wrap;
  justify-content: flex-end;
}
.field-records h2 {
  font: var(--v2-type-section-heading);
  margin: 0;
}
.field-records p {
  color: var(--app-color-text-secondary);
  margin: var(--app-space-1) 0 0;
}
.field-records__timeline {
  background: color-mix(in srgb, var(--v2-color-interactive-surface) 72%, var(--v2-color-group-surface));
  border: var(--v2-border-subtle);
  border-radius: var(--v2-radius-surface);
  display: grid;
  list-style: none;
  margin: 0;
  padding: 0 var(--v2-space-5);
}
.field-records__timeline > li {
  display: grid;
  gap: var(--v2-space-3);
  grid-template-columns: auto minmax(0, 1fr);
  padding: var(--v2-space-4) 0;
}
.field-records__timeline > li > span {
  background: var(--v2-color-border-strong);
  border-radius: var(--v2-radius-pill);
  height: var(--v2-space-2);
  margin-top: var(--v2-space-5);
  width: var(--v2-space-2);
}
.field-records__timeline article {
  display: grid;
  gap: var(--v2-space-2);
  min-width: 0;
}
.field-records__timeline h3 {
  font-size: var(--app-type-body-large-size);
  margin: var(--app-space-2) 0 0;
}
.field-records__timeline time {
  color: var(--app-color-text-muted);
  font-size: var(--app-type-caption-size);
}
@media (max-width: 767px) {
  .field-records > header,
  .field-records__timeline article > header {
    flex-direction: column;
  }
  .field-records > header > div:last-child {
    justify-content: flex-start;
  }
  .field-records__timeline {
    gap: var(--app-space-2);
  }
  .field-records__timeline > li {
    grid-template-columns: 1fr;
  }
  .field-records__timeline > li > span {
    display: none;
  }
}
</style>
