import { beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive, ref } from 'vue'

import { flushPromises, mount } from '@vue/test-utils'

import type { GoogleHealthStatus } from '@/features/integrations/types'

import i18n from '@/i18n'
import { apiFetch } from '@/services/http'
import GoogleHealthBanner from '@/features/integrations/components/GoogleHealthBanner.vue'
import GoogleHealthCard from '@/features/integrations/components/GoogleHealthCard.vue'
import {
  fetchGoogleHealthStatus,
  startGoogleHealthLink,
  syncGoogleHealth,
  unlinkGoogleHealth,
} from '@/features/integrations/services/googleHealth'

vi.mock('@/services/http', () => ({
  apiFetch: vi.fn<typeof apiFetch>(),
}))

describe('googleHealth service', () => {
  beforeEach(() => {
    vi.mocked(apiFetch).mockReset()
  })

  it('maps the status DTO and never exposes tokens', async () => {
    vi.mocked(apiFetch).mockResolvedValue({
      configured: true,
      linked: true,
      access_token_expires_at: '2026-10-20T20:00:00+00:00',
      redirect_uri: 'http://localhost:8080/api/v1/googlehealth/callback',
      broken_at: null,
      last_sync_at: '2026-10-20T19:00:00+00:00',
      sync_overdue: false,
    })

    const status = await fetchGoogleHealthStatus()

    expect(apiFetch).toHaveBeenCalledWith('/googlehealth/status', { signal: undefined })
    expect(status).toEqual({
      configured: true,
      linked: true,
      redirectUri: 'http://localhost:8080/api/v1/googlehealth/callback',
      brokenAt: null,
      lastSyncAt: '2026-10-20T19:00:00+00:00',
      syncOverdue: false,
    })
  })

  it('startGoogleHealthLink POSTs and returns the consent URL', async () => {
    vi.mocked(apiFetch).mockResolvedValue({ url: 'https://accounts.google.com/x' })

    await expect(startGoogleHealthLink()).resolves.toBe('https://accounts.google.com/x')
    expect(apiFetch).toHaveBeenCalledWith('/googlehealth/auth-url', { method: 'POST' })
  })

  it('syncGoogleHealth POSTs the number of days (void)', async () => {
    vi.mocked(apiFetch).mockResolvedValue(undefined)

    await syncGoogleHealth(30)

    expect(apiFetch).toHaveBeenCalledWith('/googlehealth/sync?days=30', {
      method: 'POST',
      responseType: 'void',
    })
  })

  it('unlinkGoogleHealth DELETEs the link (void)', async () => {
    vi.mocked(apiFetch).mockResolvedValue(undefined)

    await unlinkGoogleHealth()

    expect(apiFetch).toHaveBeenCalledWith('/googlehealth/link', {
      method: 'DELETE',
      responseType: 'void',
    })
  })
})

// --- Card ---------------------------------------------------------------

const status = ref<GoogleHealthStatus | undefined>()
function linkStatus(overrides: Partial<GoogleHealthStatus> = {}): GoogleHealthStatus {
  return {
    configured: true,
    linked: true,
    redirectUri: 'http://x/cb',
    brokenAt: null,
    lastSyncAt: null,
    syncOverdue: false,
    ...overrides,
  }
}

const refetch = vi.fn<() => Promise<void>>()
const startMutate = vi.fn<(...args: unknown[]) => void>()
const unlinkMutate = vi.fn<(...args: unknown[]) => void>()
const isAuthenticated = ref(true)
const routeQuery = ref<Record<string, string>>({})
const replace = vi.fn<(...args: unknown[]) => void>()
const toasts = {
  success: vi.fn<(...args: unknown[]) => void>(),
  error: vi.fn<(...args: unknown[]) => void>(),
  info: vi.fn<(...args: unknown[]) => void>(),
}

vi.mock('@/features/integrations/composables/useIntegrations', () => ({
  useGoogleHealthStatusQuery: () => ({
    data: status,
    isPending: ref(false),
    isError: ref(false),
    refetch,
  }),
  useStartGoogleHealthLinkMutation: () => ({ mutate: startMutate, isPending: ref(false) }),
  useSyncGoogleHealthMutation: () => ({
    mutate: vi.fn<(...args: unknown[]) => void>(),
    isPending: ref(false),
  }),
  useUnlinkGoogleHealthMutation: () => ({ mutate: unlinkMutate, isPending: ref(false) }),
}))

vi.mock('@/features/auth/stores/auth', () => ({
  useAuthStore: () => reactive({ isAuthenticated }),
}))

vi.mock('vue-router', () => ({
  RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  useRoute: () => ({
    get query() {
      return routeQuery.value
    },
  }),
  useRouter: () => ({ replace }),
}))

vi.mock('@/composables/useToasts', () => ({ useToasts: () => toasts }))

function mountCard() {
  return mount(GoogleHealthCard, {
    global: {
      plugins: [i18n],
      stubs: { ConfirmDialog: true, DropdownMenu: true, DropdownMenuTrigger: true },
    },
  })
}

describe('GoogleHealthCard', () => {
  beforeEach(() => {
    status.value = undefined
    routeQuery.value = {}
    refetch.mockReset().mockResolvedValue(undefined)
    startMutate.mockReset()
    replace.mockReset()
    Object.values(toasts).forEach((toast) => toast.mockReset())
  })

  it('disables connect and explains why when the server has no OAuth client', () => {
    status.value = linkStatus({ configured: false, linked: false })

    const wrapper = mountCard()

    expect(wrapper.find('button').attributes('disabled')).toBeDefined()
    expect(wrapper.text()).toContain('GOOGLE_HEALTH_CLIENT_ID')
  })

  it('shows the redirect URI to register and starts linking on connect', async () => {
    status.value = linkStatus({
      linked: false,
      redirectUri: 'http://localhost:8080/api/v1/googlehealth/callback',
    })

    const wrapper = mountCard()
    expect(wrapper.text()).toContain('http://localhost:8080/api/v1/googlehealth/callback')

    await wrapper.find('button').trigger('click')

    expect(startMutate).toHaveBeenCalledTimes(1)
  })

  it('shows the connected badge when linked', () => {
    status.value = linkStatus({ configured: true, linked: true })

    expect(mountCard().text()).toContain('Connected')
  })

  it.each([
    ['linked', 'success'],
    ['denied', 'error'],
    ['scopes', 'error'],
    ['error', 'error'],
  ] as const)('reports ?googlehealth=%s once and clears the parameter', async (result, toast) => {
    status.value = linkStatus({ configured: true, linked: true })
    routeQuery.value = { googlehealth: result, other: '1' }

    mountCard()
    await flushPromises()

    expect(toasts[toast]).toHaveBeenCalledTimes(1)
    expect(refetch).toHaveBeenCalledTimes(1)
    expect(replace).toHaveBeenCalledWith({ query: { other: '1' } })
  })

  it('does nothing special without the result parameter', async () => {
    status.value = linkStatus({ configured: true, linked: true })

    mountCard()
    await flushPromises()

    expect(toasts.success).not.toHaveBeenCalled()
    expect(replace).not.toHaveBeenCalled()
  })
})

describe('GoogleHealthBanner', () => {
  const mountBanner = () => mount(GoogleHealthBanner, { global: { plugins: [i18n] } })

  beforeEach(() => {
    isAuthenticated.value = true
    status.value = undefined
    startMutate.mockReset()
    unlinkMutate.mockReset()
  })

  it.each([
    ['the status is unknown', undefined],
    ['the link works', linkStatus({ lastSyncAt: '2026-12-25T10:00:00Z' })],
    ['the user removed the link', linkStatus({ linked: false })],
  ])('stays away when %s', (_case, value) => {
    status.value = value

    expect(mountBanner().text()).toBe('')
  })

  it('says when the link broke and starts linking again', async () => {
    status.value = linkStatus({ linked: false, brokenAt: '2026-10-28T12:00:00Z' })

    const wrapper = mountBanner()
    expect(wrapper.text()).toContain('October 28')

    await wrapper.findAll('button')[0]!.trigger('click')
    expect(startMutate).toHaveBeenCalledTimes(1)
  })

  it('can be ended by leaving Google Health off', async () => {
    status.value = linkStatus({ linked: false, brokenAt: '2026-10-28T12:00:00Z' })

    await mountBanner().findAll('button')[1]!.trigger('click')

    expect(unlinkMutate).toHaveBeenCalledTimes(1)
  })

  it('warns about an overdue sync without asking to link again', () => {
    status.value = linkStatus({ syncOverdue: true, lastSyncAt: '2026-10-21T12:00:00Z' })

    const wrapper = mountBanner()

    expect(wrapper.text()).toContain('October 21')
    expect(wrapper.find('button').exists()).toBe(false)
    expect(wrapper.find('a').attributes('href')).toBe('/settings/integrations')
  })

  it('is gone after logging out', () => {
    isAuthenticated.value = false
    status.value = linkStatus({ linked: false, brokenAt: '2026-10-28T12:00:00Z' })

    expect(mountBanner().text()).toBe('')
  })
})
