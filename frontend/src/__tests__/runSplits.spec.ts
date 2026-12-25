import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { mount } from '@vue/test-utils'

import type { RunSplit, RunSplits } from '@/features/runSplits/runSplits'

import i18n from '@/i18n'
import RunSplitsCard from '@/features/runSplits/components/RunSplitsCard.vue'
import { apiFetch } from '@/services/http'

vi.mock('@/services/http', () => ({ apiFetch: vi.fn<typeof apiFetch>() }))

const data = ref<RunSplits | undefined>()

vi.mock('@/features/runSplits/runSplits', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/features/runSplits/runSplits')>()),
  useRunSplitsQuery: () => ({ data }),
}))

function split(number: number, paceS: number, extra: Partial<RunSplit> = {}): RunSplit {
  return {
    number,
    distanceM: 1000,
    paceS,
    averageHr: 140,
    netElevationM: 12,
    gpsGap: false,
    ...extra,
  }
}

function run(splits: RunSplit[], extra: Partial<RunSplits> = {}): RunSplits {
  return { splits, fastest: null, slowest: null, missingStartS: 0, missingEndS: 0, ...extra }
}

const mountCard = () =>
  mount(RunSplitsCard, { props: { activityId: 66 }, global: { plugins: [i18n] } })

describe('fetchRunSplits', () => {
  it('reads one run and maps it', async () => {
    const { fetchRunSplits } = await vi.importActual<
      typeof import('@/features/runSplits/runSplits')
    >('@/features/runSplits/runSplits')
    vi.mocked(apiFetch).mockResolvedValue({
      splits: [
        {
          number: 1,
          distance_m: 1000,
          moving_s: 363,
          pace_s_per_km: 363,
          average_hr: 124,
          net_elevation_m: -16,
          gps_gap: false,
        },
      ],
      fastest: null,
      slowest: null,
      missing_start_s: null,
      missing_end_s: null,
    })

    const result = await fetchRunSplits(66)

    expect(vi.mocked(apiFetch).mock.calls[0]?.[0]).toBe('/run_splits/activities/66')
    expect(result).toEqual(run([split(1, 363, { averageHr: 124, netElevationM: -16 })]))
  })
})

describe('RunSplitsCard', () => {
  beforeEach(() => {
    data.value = undefined
  })

  it('stays away without splits', () => {
    expect(mountCard().find('[data-testid="run-splits"]').exists()).toBe(false)
    data.value = run([])
    expect(mountCard().find('[data-testid="run-splits"]').exists()).toBe(false)
  })

  it('shows each kilometre and points out the fastest and slowest', () => {
    data.value = run(
      [split(1, 363), split(2, 401), split(3, 365), split(4, 380, { distanceM: 450 })],
      { fastest: 1, slowest: 2 },
    )

    const rows = mountCard().findAll('tbody tr')

    expect(rows.map((row) => row.find('th').text())).toEqual(['1', '2', '3', '0.45'])
    expect(rows[0]!.text()).toContain('6:03')
    expect(rows[0]!.text()).toContain('Fastest')
    expect(rows[1]!.text()).toContain('Slowest')
    expect(rows[2]!.text()).not.toMatch(/Fastest|Slowest/)
    expect(rows[0]!.text()).toContain('+12 m')
  })

  it('leaves out columns with no data at all', () => {
    data.value = run([split(1, 363, { averageHr: null, netElevationM: null })])

    expect(mountCard().findAll('thead th')).toHaveLength(2)
  })

  it('says when the GPS started late, and marks a pace that may be off', () => {
    data.value = run([split(1, 413, { gpsGap: true })], { missingStartS: 640, missingEndS: 1 })

    const wrapper = mountCard()

    expect(wrapper.text()).toContain('10:40')
    expect(wrapper.find('abbr').exists()).toBe(true)
  })

  it('does not mention a second or two missing', () => {
    data.value = run([split(1, 363)], { missingStartS: 3, missingEndS: 1 })

    expect(mountCard().text()).not.toContain('GPS')
  })
})
