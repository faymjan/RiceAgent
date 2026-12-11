<template>
  <EntryExperienceShell>
    <div class="login-page">
      <header class="login-page__header">
        <p>账号登录</p>
        <h1>登录到 Rice Agent</h1>
        <span>继续使用已授权的智能助手与生产工作流。</span>
      </header>

      <AppAlert v-if="reason === 'expired'" class="login-page__session-alert" tone="warning" title="登录状态已过期">
        请重新登录后继续。完成登录后将进入默认工作空间。
      </AppAlert>

      <form class="login-page__form" @submit.prevent="submit">
        <AppInput v-model="identifier" label="账号" name="identifier" autocomplete="username" required :disabled="loading" />
        <PasswordField v-model="password" required :disabled="loading" />
        <AppAlert v-if="error" class="login-page__error" tone="error" :title="errorTitle">{{ error }}</AppAlert>
        <AppButton class="login-page__submit" type="submit" size="large" :loading="loading">{{ loading ? '正在登录…' : '登录' }}</AppButton>
      </form>

      <p class="login-page__security"><LockKeyhole :size="15" aria-hidden="true" /> 登录后仅加载当前账号已获授权的组织与数据范围。</p>
    </div>
  </EntryExperienceShell>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { LockKeyhole } from '@lucide/vue'
import { AppAlert, AppButton, AppInput } from '@/design'
import EntryExperienceShell from '@/presentation/components/entry/EntryExperienceShell.vue'
import PasswordField from '@/presentation/components/entry/PasswordField.vue'
import type { LoggedOutReason } from '@/stores/auth'

const props = withDefaults(defineProps<{ loading?: boolean; error?: string; reason?: LoggedOutReason }>(), {
  loading: false,
  error: '',
  reason: 'restore',
})
const emit = defineEmits<{ (event: 'submit', credentials: { identifier: string; password: string }): void }>()
const identifier = ref('')
const password = ref('')
const errorTitle = computed(() => props.error.includes('账号或密码') ? '请检查登录信息' : '暂时无法登录')

function submit() {
  emit('submit', { identifier: identifier.value, password: password.value })
}
</script>

<style scoped>
.login-page { margin: 0 auto; max-width: 430px; }
.login-page__header { display: grid; gap: var(--v2-space-2); }
.login-page__header p { color: var(--v2-entry-accent-text); font: var(--v2-type-label); letter-spacing: .08em; margin: 0; }
.login-page__header h1 { color: var(--v2-entry-title); font: var(--v2-type-page-title); margin: 0; }
.login-page__header span { color: var(--v2-color-text-secondary); font: var(--v2-type-body); }
.login-page__session-alert { margin-top: var(--v2-space-5); }
.login-page__form { display: grid; gap: var(--v2-space-4); margin-top: var(--v2-space-7); }
.login-page__form :deep(.app-input-wrap) { min-height: var(--v2-control-lg); }
.login-page__form :deep(.app-input) { height: 46px; }
.login-page__submit { margin-top: var(--v2-space-1); width: 100%; }
.login-page__security { align-items: flex-start; color: var(--v2-color-text-tertiary); display: flex; font: var(--v2-type-caption); gap: var(--v2-space-2); margin: var(--v2-space-5) 0 0; }
.login-page__security svg { color: var(--v2-color-brand-active); flex: 0 0 auto; margin-top: 1px; }

@media (max-width: 767px) {
  .login-page { max-width: none; }
  .login-page__form { margin-top: var(--v2-space-6); }
}
</style>
