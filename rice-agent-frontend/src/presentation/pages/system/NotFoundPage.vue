<template>
  <AppPageLayout surface="data">
    <AppEmptyState title="页面不存在" description="该地址无法识别，可能已被移动或尚未开放。">
      <template #icon><FileQuestion :size="24" /></template>
      <template #actions><AppButton @click="router.push({ name: ROUTE_NAMES.assistant })">返回智能助手</AppButton></template>
    </AppEmptyState>
  </AppPageLayout>
</template>

<script setup lang="ts">
import { FileQuestion } from '@lucide/vue'
import { useRouter } from 'vue-router'
import { AppButton, AppEmptyState } from '@/design'
import AppPageLayout from '@/presentation/layouts/AppPageLayout.vue'
import { ROUTE_NAMES } from '@/router/routeNames'
const router = useRouter()
</script>
