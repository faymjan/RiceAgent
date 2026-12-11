<template><AppStateObject state="unauthorized" :title="title" :description="description" /></template>
<script setup lang="ts">
import AppStateObject from './AppStateObject.vue'
withDefaults(defineProps<{ title?: string; description?: string }>(), { title: '无权访问此内容', description: '受限对象不会显示。' })
</script>
