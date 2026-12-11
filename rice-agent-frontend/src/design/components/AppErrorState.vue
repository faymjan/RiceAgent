<template>
  <AppStateObject state="error" :title="title" :description="description"><template #actions><slot name="actions" /></template></AppStateObject>
</template>
<script setup lang="ts">
import AppStateObject from './AppStateObject.vue'
withDefaults(defineProps<{ title?: string; description?: string }>(), { title: '暂时无法完成请求', description: '' })
</script>
