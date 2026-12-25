<script setup lang="ts">
import { computed, ref } from 'vue'
import { storeToRefs } from 'pinia'
import { useI18n } from 'vue-i18n'
import { RouterLink } from 'vue-router'

import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { useToasts } from '@/composables/useToasts'
import { useAuthStore } from '@/features/auth/stores/auth'
import {
  useGoogleHealthStatusQuery,
  useStartGoogleHealthLinkMutation,
  useUnlinkGoogleHealthMutation,
} from '@/features/integrations/composables/useIntegrations'

/**
 * Tells the user, on every page, that tours have stopped coming in from Google
 * Health: either Google rejected the link, or no sync has got through for a day.
 */
const { t, locale } = useI18n()
const toasts = useToasts()
const { isAuthenticated } = storeToRefs(useAuthStore())

const { data: status } = useGoogleHealthStatusQuery()
const startMutation = useStartGoogleHealthLinkMutation()
const unlinkMutation = useUnlinkGoogleHealthMutation()

// Held true through the full-page redirect so the button stays busy.
const isRedirecting = ref(false)

const problem = computed<'broken' | 'overdue' | null>(() => {
  if (!isAuthenticated.value || !status.value) {
    return null
  }
  if (status.value.brokenAt && !status.value.linked) {
    return 'broken'
  }
  return status.value.syncOverdue ? 'overdue' : null
})

const since = computed(() => {
  const value = problem.value === 'broken' ? status.value?.brokenAt : status.value?.lastSyncAt
  return value
    ? new Intl.DateTimeFormat(locale.value, { day: 'numeric', month: 'long' }).format(
        new Date(value),
      )
    : ''
})

function reconnect(): void {
  startMutation.mutate(undefined, {
    onSuccess: (url) => {
      isRedirecting.value = true
      window.location.assign(url)
    },
    onError: () => toasts.error(t('settings.integrations.googleHealth.connectError')),
  })
}

/** Leaves Google Health off on purpose, which also ends the warning. */
function leaveOff(): void {
  unlinkMutation.mutate(undefined, {
    onError: () => toasts.error(t('settings.integrations.googleHealth.unlinkError')),
  })
}
</script>

<template>
  <Alert v-if="problem" kind="warning" class="mb-3">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="min-w-0 flex-1 basis-64">
        {{ t(`settings.integrations.googleHealth.${problem}Banner`, { date: since }) }}
      </p>
      <div v-if="problem === 'broken'" class="flex flex-wrap gap-2">
        <Button
          size="sm"
          :disabled="!status?.configured || startMutation.isPending.value || isRedirecting"
          @click="reconnect"
        >
          {{ t('settings.integrations.googleHealth.reconnect') }}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          :disabled="unlinkMutation.isPending.value"
          @click="leaveOff"
        >
          {{ t('settings.integrations.googleHealth.leaveOff') }}
        </Button>
      </div>
      <RouterLink v-else to="/settings/integrations" class="underline underline-offset-4">
        {{ t('settings.integrations.googleHealth.seeSettings') }}
      </RouterLink>
    </div>
  </Alert>
</template>
