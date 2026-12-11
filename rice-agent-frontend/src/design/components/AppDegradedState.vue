<template>
  <AppStateObject state="degraded" :title="title" :description="description"><template #actions><slot name="actions" /></template></AppStateObject>
</template>
<script setup lang="ts">
import AppStateObject from './AppStateObject.vue'
withDefaults(defineProps<{ title?: string; description?: string }>(), { title: '部分信息暂不可用', description: '仅显示已确认内容。' })
</script>
