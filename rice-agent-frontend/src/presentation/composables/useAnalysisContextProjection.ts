import { onBeforeUnmount, watchEffect } from 'vue'
import type { AnalysisContextProjection } from '@/presentation/services/analysisContextProjection'
import { clearAnalysisContext, publishAnalysisContext } from '@/presentation/services/analysisContextProjection'

export function useAnalysisContextProjection(project: () => AnalysisContextProjection) {
  const owner = Symbol('analysis-context-projection')
  watchEffect(() => publishAnalysisContext(owner, project()))
  onBeforeUnmount(() => clearAnalysisContext(owner))
}
