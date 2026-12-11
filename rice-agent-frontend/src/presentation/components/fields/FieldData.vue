<template>
  <div class="field-data">
    <header class="field-data__header">
      <div>
        <h2>田块数据</h2>
        <p>遥感影像和土壤采样都保持各自真实来源与授权边界。</p>
      </div>
      <div class="field-data__actions">
        <AppButton
          v-if="canUpload"
          size="small"
          variant="secondary"
          @click="uploadOpen = true"
          ><template #leading><Upload :size="16" aria-hidden="true" /></template
          >上传影像</AppButton
        ><AppButton size="small" variant="secondary" @click="emit('retry')"
          >重试</AppButton
        >
      </div>
    </header>
    <AppTabs
      v-model="category"
      :items="categories"
      label="数据分类"
      id-prefix="field-data"
    /><AppAlert v-if="error" tone="error" title="暂时无法加载数据">{{
      error
    }}</AppAlert>
    <AppAlert v-if="assets.length" tone="info" title="空间成果与文件状态">当前页面仅展示已登记数据及其可用性；没有可核验的空间地图或成果文件时，不会显示地图或下载入口。</AppAlert>
    <section
      v-if="category === 'all' || category === 'imagery'"
      aria-labelledby="imagery-title"
    >
      <h2 id="imagery-title">遥感影像</h2>
      <AppEmptyState
        v-if="!assets.length"
        title="还没有遥感影像"
        description="当前田块暂无已登记的遥感影像。"
      />
      <ul v-else class="field-data__asset-list">
        <AssetRow v-for="asset in displayAssets" :key="asset.assetId" :asset="asset" @select="selectedAsset = asset" />
      </ul>
    </section>
    <section
      v-if="category === 'all' || category === 'soil'"
      aria-labelledby="soil-title"
    >
      <h2 id="soil-title">土壤</h2>
      <AppEmptyState
        v-if="!soil.sampleCount"
        title="暂无土壤数据"
        description="当前没有确认到这块田的土壤采样数据。"
      /><div v-else class="field-data__soil"
        ><header>
          <div>
            <strong>{{ soil.scopeLabel }}</strong>
            <p>
              {{
                soil.latestSampleDate
                  ? `最近采样 ${formatDate(soil.latestSampleDate)}`
                  : `${soil.sampleCount} 个采样点`
              }}
            </p>
          </div>
          <AppStatus state="neutral">{{ soil.sampleCount }} 点</AppStatus>
        </header>
        <dl>
          <div v-for="metric in soil.metrics" :key="metric.label">
            <dt>{{ metric.label }}</dt>
            <dd>
              {{ metric.value
              }}<small v-if="metric.unit"> {{ metric.unit }}</small>
            </dd>
          </div>
        </dl></div
      >
    </section>
    <AppDrawer
      :open="Boolean(selectedAsset)"
      title="影像详情"
      @close="selectedAsset = null"
      ><AssetDetailPanel v-if="selectedAsset" :asset="selectedAsset" :show-field-action="false" /><div v-if="selectedAsset" class="field-data__asset-actions"><AppButton v-if="selectedAssetTool" variant="secondary" @click="openSelectedAssetTool">{{ selectedAssetTool.label }}</AppButton><AppButton variant="secondary" @click="emit('ask-ai')">让 AI 解释此数据</AppButton></div></AppDrawer
    ><AppDrawer :open="uploadOpen" title="上传影像" @close="uploadOpen = false"
      ><AppAlert tone="info" title="当前田块上传"
        >农场和田块已按授权目录锁定；请选择真实种植季，页面不会自动猜测。</AppAlert
      ><ImageryUpload
        v-if="uploadOpen"
        :farm-id="farmId"
        :field-id="fieldId"
        :season-id="seasonId"
        context-locked
        @uploaded="handleUploaded"
    /></AppDrawer>
  </div>
</template>
<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from "vue";
import { Upload } from "@lucide/vue";
import {
  AppAlert,
  AppButton,
  AppDrawer,
  AppEmptyState,
  AppStatus,
  AppTabs,
} from "@/design";
import type {
  FieldAssetPresentation,
  FieldSoilPresentation,
} from "@/domain/farm";
import AssetRow from "@/presentation/components/assets/AssetRow.vue";
import AssetDetailPanel from "@/presentation/components/assets/AssetDetailPanel.vue";
const props = defineProps<{
  assets: FieldAssetPresentation[];
  soil: FieldSoilPresentation;
  error?: string;
  canUpload: boolean;
  farmId: string;
  farmName: string;
  fieldId: string;
  fieldName: string;
  seasonId?: string;
  seasonName?: string;
}>();
const emit = defineEmits<{
  (event: "retry"): void;
  (event: "uploaded"): void;
  (event: "ask-ai"): void;
  (event: "open-tool", payload: { tool: 'rgb' | 'multispectral'; assetId: string }): void;
}>();
const selectedAsset = ref<FieldAssetPresentation | null>(null);
const selectedAssetTool = computed(() => {
  if (!selectedAsset.value) return null
  if (/\bRGB\b/i.test(selectedAsset.value.modality)) return { tool: 'rgb' as const, label: '使用 RGB 追肥工具' }
  if (/M3M|多光谱/i.test(selectedAsset.value.modality)) return { tool: 'multispectral' as const, label: '查看多光谱追肥条件' }
  return null
})
const displayAssets = computed(() => props.assets.map(asset => ({
  ...asset,
  farmName: props.farmName,
  fieldName: props.fieldName,
  seasonName: props.seasonName || '未选择生产季',
  scopeLabel: [props.farmName, props.fieldName, props.seasonName].filter(Boolean).join(' · '),
})));
const uploadOpen = ref(false);
const category = ref("all");
const categories = [
  { id: "all", label: "全部" },
  { id: "imagery", label: "遥感影像" },
  { id: "soil", label: "土壤" },
];
const ImageryUpload = defineAsyncComponent(
  () => import("@/components/rice-agent/ImageryUploadCenter.vue"),
);
function handleUploaded() {
  uploadOpen.value = false;
  emit("uploaded");
}
function openSelectedAssetTool() {
  if (!selectedAsset.value || !selectedAssetTool.value) return
  emit('open-tool', { tool: selectedAssetTool.value.tool, assetId: selectedAsset.value.assetId })
  selectedAsset.value = null
}
function formatDate(value: string) {
  return value ? value.slice(0, 10) : "日期未登记";
}
</script>
<style scoped>
.field-data,
.field-data section {
  display: grid;
  gap: var(--app-space-4);
}
.field-data {
  gap: var(--app-space-6);
}
.field-data > section { background: color-mix(in srgb, var(--v2-color-interactive-surface) 72%, var(--v2-color-group-surface)); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); padding: var(--v2-space-5); }
.field-data__header,
.field-data__soil > header {
  align-items: flex-start;
  display: flex;
  gap: var(--app-space-4);
  justify-content: space-between;
}
.field-data__header h2,
.field-data section > h2 {
  font: var(--v2-type-section-heading);
  margin: 0;
}
.field-data p {
  color: var(--app-color-text-secondary);
  margin: var(--app-space-1) 0 0;
}
.field-data__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--app-space-2);
}
.field-data__asset-actions { display: grid; gap: var(--v2-space-3); }
.field-data__asset-list { list-style: none; margin: 0; padding: 0; }
.field-data__soil {
  background: var(--v2-color-bg-surface-secondary);
  border-radius: var(--v2-radius-surface);
  display: grid;
  gap: var(--v2-space-4);
  padding: var(--v2-space-5);
}
.field-data__soil dl {
  display: grid;
  gap: var(--app-space-3);
  grid-template-columns: repeat(5, minmax(0, 1fr));
  margin: 0;
}
.field-data__soil dl > div {
  padding: var(--v2-space-2) 0;
}
.field-data dt {
  color: var(--app-color-text-muted);
  font-size: var(--app-type-caption-size);
}
.field-data dd {
  font-weight: 600;
  margin: var(--app-space-1) 0 0;
}
@media (max-width: 1023px) {
  .field-data__soil dl {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 767px) {
  .field-data__header,
  .field-data__soil > header {
    flex-direction: column;
  }
  .field-data__soil {
    padding: var(--v2-space-4);
  }
  .field-data > section { padding: var(--v2-space-4); }
  .field-data__soil dl {
    grid-template-columns: 1fr;
  }
}
</style>
