<script setup lang="ts">
/**
 * On a run's page: the pace of each kilometre. The bar is the speed against the
 * fastest kilometre, so an even run gives even bars.
 */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import { Badge } from '@/components/ui/badge'
import { Card } from '@/components/ui/card'
import { formatPaceClock } from '@/features/activities/utils/format'
import { useRunSplitsQuery, type RunSplit } from '@/features/runSplits/runSplits'

/** A shorter hole in the track is not worth a note. */
const MIN_MISSING_S = 60

const props = defineProps<{ activityId: number }>()

const { t, n } = useI18n()
const { data } = useRunSplitsQuery(() => props.activityId)

const splits = computed(() => data.value?.splits ?? [])
const bestPace = computed(() => Math.min(...splits.value.map((split) => split.paceS)))
const showHr = computed(() => splits.value.some((split) => split.averageHr !== null))
const showClimb = computed(() => splits.value.some((split) => split.netElevationM !== null))

const missing = computed(() => {
  const start = data.value?.missingStartS ?? 0
  const end = data.value?.missingEndS ?? 0
  if (start >= MIN_MISSING_S) {
    return t('activities.runSplits.missingStart', { time: formatPaceClock(start) })
  }
  return end >= MIN_MISSING_S
    ? t('activities.runSplits.missingEnd', { time: formatPaceClock(end) })
    : null
})

function label(split: RunSplit): string {
  return split.distanceM >= 1000
    ? n(split.number)
    : n(split.distanceM / 1000, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function climb(metres: number | null): string {
  return metres === null ? '–' : `${n(Math.round(metres), { signDisplay: 'exceptZero' })} m`
}
</script>

<template>
  <Card v-if="splits.length > 0" class="flex flex-col gap-3" data-testid="run-splits">
    <h2 class="text-card-heading">{{ t('activities.runSplits.title') }}</h2>
    <p v-if="missing" class="text-hint">{{ missing }}</p>
    <table class="w-full text-body tabular-nums">
      <thead>
        <tr class="text-left text-caption">
          <th scope="col" class="w-12 py-1 font-normal">km</th>
          <th scope="col" class="py-1 font-normal">{{ t('activities.runSplits.pace') }}</th>
          <th v-if="showHr" scope="col" class="w-16 py-1 text-right font-normal">
            {{ t('activities.runSplits.heartRate') }}
          </th>
          <th v-if="showClimb" scope="col" class="w-20 py-1 text-right font-normal">
            {{ t('activities.runSplits.climb') }}
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="split in splits" :key="split.number" class="border-t border-border">
          <th scope="row" class="py-1.5 text-left font-normal">{{ label(split) }}</th>
          <td class="py-1.5">
            <div class="flex items-center gap-2">
              <span class="w-14 shrink-0 font-medium">
                <template v-if="split.gpsGap">
                  <abbr :title="t('activities.runSplits.gpsGap')" class="no-underline">≈</abbr>
                </template>
                {{ formatPaceClock(split.paceS) }}
              </span>
              <span class="h-2 min-w-0 flex-1" aria-hidden="true">
                <span
                  class="block h-full rounded-full bg-primary"
                  :class="{ 'opacity-50': split.number !== data?.fastest }"
                  :style="{ width: `${(bestPace / split.paceS) * 100}%` }"
                />
              </span>
              <Badge v-if="split.number === data?.fastest" variant="secondary">
                {{ t('activities.runSplits.fastest') }}
              </Badge>
              <Badge v-else-if="split.number === data?.slowest" variant="outline">
                {{ t('activities.runSplits.slowest') }}
              </Badge>
            </div>
          </td>
          <td v-if="showHr" class="py-1.5 text-right">
            {{ split.averageHr === null ? '–' : n(Math.round(split.averageHr)) }}
          </td>
          <td v-if="showClimb" class="py-1.5 text-right">{{ climb(split.netElevationM) }}</td>
        </tr>
      </tbody>
    </table>
  </Card>
</template>
