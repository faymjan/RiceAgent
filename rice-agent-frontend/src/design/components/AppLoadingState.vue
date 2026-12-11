<template>
  <AppStateObject state="loading" :title="title" :description="description"><template #actions><slot name="actions" /></template></AppStateObject>
</template>
<script setup lang="ts">
import AppStateObject from './AppStateObject.vue'
withDefaults(defineProps<{ title?: string; description?: string }>(), { title: '正在加载', description: '' })
</script>
