<template>
  <slot v-if="decision.allowed" />
  <AccessDeniedPage v-else />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { evaluateRouteAccess } from '@/router/access'
import { useAuthStore } from '@/stores/auth'
import AccessDeniedPage from './AccessDeniedPage.vue'

const route = useRoute()
const authStore = useAuthStore()
const decision = computed(() => evaluateRouteAccess(route.meta, authStore.authContext))
</script>
