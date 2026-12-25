<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink, useRoute } from 'vue-router'
import { ArrowLeft } from '@lucide/vue'

import type { GeoPoint } from '@/composables/useMapProvider'
import type { ActivityOwner, HrZoneBucket } from '@/features/activities/types'
import type { StreamChart } from '@/features/activities/utils/streams'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ErrorState } from '@/components/ui/error-state'
import { Skeleton } from '@/components/ui/skeleton'
import { useCurrentUser } from '@/features/auth/composables/useCurrentUser'
import ActivityDetailHeader from '@/features/activities/components/ActivityDetailHeader.vue'
import ActivityHrZones from '@/features/activities/components/ActivityHrZones.vue'
import ActivitySegments from '@/features/segments/components/ActivitySegments.vue'
import ActivityMap from '@/features/activities/components/ActivityMap.vue'
import ActivityMediaCard from '@/features/activities/components/ActivityMediaCard.vue'
import ActivityMetricsGrid from '@/features/activities/components/ActivityMetricsGrid.vue'
import ActivityPrivacyAlerts from '@/features/activities/components/ActivityPrivacyAlerts.vue'
import ActivityStreamChart from '@/features/activities/components/ActivityStreamChart.vue'
import ActivityWorkoutSets from '@/features/activities/components/ActivityWorkoutSets.vue'
import ActivityNewCells from '@/features/coverageMap/components/ActivityNewCells.vue'
import RunSplitsCard from '@/features/runSplits/components/RunSplitsCard.vue'
import { activityTypeIsRunning } from '@/features/activities/utils/activityType'
import ActivityFeedbackCard from '@/features/feedback/components/ActivityFeedbackCard.vue'
import { useActivityEffortsQuery } from '@/features/segments/composables/useSegments'
import { formatSeconds } from '@/features/segments/utils/geo'
import { milestoneOf, milestoneText } from '@/features/segments/utils/milestone'
import { segmentHighlights, timedTrackPoints } from '@/features/segments/utils/onRoute'
import {
  useActivityExerciseTitlesQuery,
  useActivityOwnerQuery,
  useActivityQuery,
  useActivitySetsQuery,
  useActivityStreamsQuery,
  useActivityWorkoutStepsQuery,
  useDisplayUnits,
} from '@/features/activities/composables/useActivityDetail'
import {
  buildMetricVisibility,
  canViewField,
  isActivityOwner,
  streamMetricVisibility,
} from '@/features/activities/utils/privacy'
import { useHrZoneLimits } from '@/features/activities/composables/useHrZoneLimits'
import { useRoutePlayback } from '@/features/activities/composables/useRoutePlayback'
import { extractHrZones } from '@/features/activities/utils/hrZones'
import {
  buildMovingHrZones,
  buildStreamCharts,
  extractTrackPoints,
} from '@/features/activities/utils/streams'

const route = useRoute()
const { t } = useI18n()
const { data: currentUser } = useCurrentUser()
const units = useDisplayUnits()
// The zone limits colour the heart-rate chart as well as the zone card, so changing them in the card
// recolours the chart at once.
const { limits: hrZoneLimits } = useHrZoneLimits()

const activityId = computed(() => {
  const raw = Number(route.params.id)
  return Number.isFinite(raw) && raw > 0 ? raw : null
})

const { data: activity, isPending, isError, refetch } = useActivityQuery(activityId)

const activityLoaded = computed(() => !!activity.value)
const { data: streams } = useActivityStreamsQuery(activityId, activityLoaded)

const currentUserId = computed(() => currentUser.value?.id ?? null)

// Only the owner manages photos and segments.
const isOwner = computed(
  () => !!activity.value && isActivityOwner(activity.value, currentUserId.value),
)

const ownerQuery = useActivityOwnerQuery(activity)
const owner = computed<ActivityOwner | null>(() => {
  if (!activity.value) {
    return null
  }
  // Self: build the identity from the cached current user.
  if (currentUser.value && isActivityOwner(activity.value, currentUserId.value)) {
    return {
      name: currentUser.value.name,
      username: currentUser.value.username,
      avatarUrl: currentUser.value.avatarUrl,
    }
  }
  // Other viewers (authenticated or public): the fetched owner, or null when
  // the "show user info on public links" setting withholds it.
  return ownerQuery.data.value ?? null
})

const metricVisibility = computed(() =>
  activity.value ? buildMetricVisibility(activity.value, currentUserId.value) : null,
)

const trackPoints = computed(() => extractTrackPoints(streams.value ?? []))
const showMap = computed(
  () =>
    !!activity.value &&
    canViewField(activity.value, 'hideMap', currentUserId.value) &&
    trackPoints.value.length > 0,
)

// The segments the tour passed, drawn on its route with their standing. Only the owner has segments;
// for anyone else the query stays idle (a NaN id disables it).
const effortsQuery = useActivityEffortsQuery(() =>
  isOwner.value && activity.value ? activity.value.id : Number.NaN,
)
const segmentLines = computed(() => {
  const efforts = effortsQuery.data.value ?? []
  if (!isOwner.value || efforts.length === 0) {
    return []
  }
  return segmentHighlights(timedTrackPoints(streams.value ?? []), efforts, (effort) => {
    const milestone = milestoneOf(effort, 'moving')
    const standing = milestone
      ? t(milestoneText(milestone).key, milestoneText(milestone).values)
      : null
    return [effort.segmentName, standing, formatSeconds(effort.movingS)].filter(Boolean).join(' · ')
  })
})

// One point on the route that the map and the distance charts share: hovering a chart puts a
// marker on the map, hovering the route puts a line in the charts, and playback walks it along.
const routePoint = ref<GeoPoint | null>(null)
const playback = useRoutePlayback(
  () => trackPoints.value,
  (point) => {
    routePoint.value = point
  },
)

/** The pointer is over a chart or the route. While playing, leaving one does not clear the point. */
function onRouteHover(point: GeoPoint | null): void {
  if (point) {
    playback.stop()
    routePoint.value = point
  } else if (!playback.playing.value) {
    routePoint.value = null
  }
}

const streamCharts = computed(() => {
  if (!activity.value) {
    return []
  }
  return buildStreamCharts(
    streams.value ?? [],
    activity.value,
    units.value,
    streamMetricVisibility(activity.value, currentUserId.value),
    hrZoneLimits.value,
  )
})

// Workout steps/sets. Fetched for every activity (like laps/streams); the
// section self-hides when there is no data, mirroring v1 which fetches these
// regardless of activity type and lets data presence drive display.
const { data: workoutSteps } = useActivityWorkoutStepsQuery(activityId, activityLoaded)
const { data: workoutSets } = useActivitySetsQuery(activityId, activityLoaded)
const hasWorkoutData = computed(
  () => (workoutSteps.value?.length ?? 0) > 0 || (workoutSets.value?.length ?? 0) > 0,
)
// The exercise-name catalogue is only needed once we know workout data exists.
const { data: exerciseTitles } = useActivityExerciseTitlesQuery(hasWorkoutData)

const showWorkout = computed(
  () =>
    !!activity.value &&
    canViewField(activity.value, 'hideWorkoutSetsSteps', currentUserId.value) &&
    hasWorkoutData.value,
)

// HR zones live on the HR stream; gate them by the same HR visibility as the
// HR chart so a privacy-restricted viewer never sees them. The time in each zone is counted from
// the HR samples with the user's own limits and without the long stops; the server's split (a
// share of samples at fixed percentages of max HR) is only the fallback when the samples carry no
// time.
const movingHrZones = computed(() =>
  activity.value
    ? buildMovingHrZones(streams.value ?? [], activity.value, hrZoneLimits.value)
    : null,
)
const hrZones = computed(() => movingHrZones.value?.buckets ?? extractHrZones(streams.value ?? []))
const showHrZones = computed(
  () =>
    !!activity.value &&
    canViewField(activity.value, 'hideHr', currentUserId.value) &&
    (hrZones.value?.length ?? 0) > 0,
)

// One chart-grid panel: either a metric chart or the HR-zones card. The HR
// zones are inserted immediately after the HR chart so they sit side by side
// in the two-column grid.
type ChartGridPanel =
  | { kind: 'chart'; key: string; chart: StreamChart }
  | { kind: 'hr-zones'; key: string; zones: HrZoneBucket[] }

const chartPanels = computed<ChartGridPanel[]>(() => {
  const panels: ChartGridPanel[] = []
  const zones = showHrZones.value ? hrZones.value : null
  let zonesInserted = false
  for (const chart of streamCharts.value) {
    panels.push({ kind: 'chart', key: chart.metric, chart })
    if (chart.metric === 'hr' && zones) {
      panels.push({ kind: 'hr-zones', key: 'hr-zones', zones })
      zonesInserted = true
    }
  }
  // HR zones present but no HR chart (unlikely) — still surface them.
  if (zones && !zonesInserted) {
    panels.push({ kind: 'hr-zones', key: 'hr-zones', zones })
  }
  return panels
})

// `data` is `null` (not `undefined`) once a fetch resolves to a missing or
// non-shareable activity; distinguish that from the still-loading state.
const notFound = computed(() => !isPending.value && !isError.value && activity.value === null)
</script>

<template>
  <div class="flex flex-col gap-3">
    <Button variant="ghost" size="sm" class="self-start" @click="$router.back()">
      <ArrowLeft class="size-4" />
      {{ t('activities.back') }}
    </Button>

    <!-- Loading: mirror the summary (athlete header + metrics), the map, and the
         charts grid so the placeholder matches the load. -->
    <template v-if="isPending">
      <!-- Summary: athlete header + at-a-glance metrics (one card, as loaded). -->
      <Card class="flex flex-col gap-3" aria-busy="true">
        <div class="flex items-start justify-between gap-3">
          <div class="flex min-w-0 items-center gap-3">
            <Skeleton class="size-14 shrink-0 rounded-full" />
            <div class="space-y-2">
              <Skeleton class="h-4 w-32" />
              <Skeleton class="h-5 w-40 rounded-full" />
              <Skeleton class="h-3 w-48" />
            </div>
          </div>
          <Skeleton class="size-8 shrink-0 rounded-input" />
        </div>
        <Skeleton class="h-7 w-2/3" />
        <div class="border-t border-border pt-4">
          <div class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <Skeleton v-for="n in 6" :key="n" class="h-16 rounded-input" />
          </div>
        </div>
      </Card>

      <!-- Map zone: matches the map card's height. -->
      <Skeleton class="h-72 w-full rounded-card lg:h-150" />

      <!-- Charts grid: two-column stream-chart placeholders. -->
      <div class="grid gap-3 lg:grid-cols-2" aria-busy="true">
        <Card v-for="n in 4" :key="n" class="flex min-w-0 flex-col gap-3">
          <div class="flex items-center gap-2">
            <Skeleton class="size-2.5 rounded-full" />
            <Skeleton class="h-5 w-32" />
          </div>
          <Skeleton class="h-56 w-full rounded-input" />
          <div class="flex flex-wrap gap-x-6 gap-y-2">
            <div class="space-y-1">
              <Skeleton class="h-3 w-12" />
              <Skeleton class="h-4 w-16" />
            </div>
            <div class="space-y-1">
              <Skeleton class="h-3 w-12" />
              <Skeleton class="h-4 w-16" />
            </div>
          </div>
        </Card>
      </div>
    </template>

    <!-- Network error -->
    <ErrorState
      v-else-if="isError"
      :title="t('activities.error.title')"
      :description="t('activities.error.description')"
    >
      <template #action="{ retry }">
        <Button
          variant="outline"
          size="sm"
          @click="
            () => {
              retry()
              refetch()
            }
          "
        >
          {{ t('activities.error.retry') }}
        </Button>
      </template>
    </ErrorState>

    <!-- Not found / not shareable -->
    <Card v-else-if="notFound" class="flex flex-col items-center gap-3 py-12 text-center">
      <p class="text-item-title">{{ t('activities.notFound.title') }}</p>
      <p class="max-w-sm text-body">
        {{ t('activities.notFound.description') }}
      </p>
      <Button as-child variant="outline" size="sm">
        <RouterLink :to="{ name: 'home' }">{{ t('activities.notFound.action') }}</RouterLink>
      </Button>
    </Card>

    <!-- Content -->
    <template v-else-if="activity && metricVisibility">
      <!-- Summary: title/user + at-a-glance metrics, before the map (v1 order). -->
      <Card class="flex flex-col gap-3">
        <ActivityDetailHeader
          :activity="activity"
          :units="units"
          :current-user-id="currentUserId"
          :owner="owner"
        />
        <div class="border-t border-border pt-4">
          <ActivityMetricsGrid :activity="activity" :units="units" :visibility="metricVisibility" />
        </div>
      </Card>

      <ActivityPrivacyAlerts :activity="activity" :current-user-id="currentUserId" />

      <!-- The map and the photos are separate cards: the photos used to be slides after the map. -->
      <div v-if="showMap" class="flex flex-col gap-1.5">
        <div class="h-72 overflow-hidden rounded-card border border-border lg:h-150">
          <ActivityMap
            :points="trackPoints"
            :highlights="segmentLines"
            :marker="routePoint"
            :playing="playback.playing.value"
            @hover="onRouteHover"
            @toggle-play="playback.toggle()"
          />
        </div>
        <ActivityNewCells
          v-if="isOwner"
          :activity-id="activity.id"
          :latitude="trackPoints[0]?.lat ?? 60"
        />
      </div>

      <ActivityMediaCard :activity-id="activity.id" :is-owner="isOwner" />

      <RunSplitsCard
        v-if="isOwner && activityTypeIsRunning(activity.activityType)"
        :activity-id="activity.id"
      />

      <ActivitySegments v-if="isOwner" :activity-id="activity.id" />

      <div v-if="chartPanels.length > 0" class="grid gap-3 lg:grid-cols-2">
        <template v-for="panel in chartPanels" :key="panel.key">
          <ActivityStreamChart
            v-if="panel.kind === 'chart'"
            :title="t(panel.chart.titleKey)"
            :render="panel.chart.render"
            :stats="panel.chart.stats"
            :positions="showMap ? panel.chart.positions : undefined"
            :cursor="routePoint"
            @hover="onRouteHover"
          />
          <Card v-else class="flex min-w-0 flex-col gap-3">
            <div class="flex items-center gap-2">
              <span class="bg-hr size-2.5 rounded-full" aria-hidden="true" />
              <h3 class="text-card-heading">{{ t('activities.hrZones.title') }}</h3>
            </div>
            <div class="flex flex-1 items-center">
              <ActivityHrZones
                :zones="panel.zones"
                :basis="
                  movingHrZones ? (movingHrZones.stopsKnown ? 'moving' : 'recorded') : undefined
                "
                :counted-s="movingHrZones?.countedS"
                :gap-s="movingHrZones?.gapS"
                class="w-full"
              />
            </div>
          </Card>
        </template>
      </div>

      <Card v-if="showWorkout" class="flex flex-col gap-3">
        <h2 class="text-card-heading">{{ t('activities.workout.title') }}</h2>
        <ActivityWorkoutSets
          :workout-steps="workoutSteps ?? []"
          :workout-sets="workoutSets ?? []"
          :exercise-titles="exerciseTitles ?? []"
        />
      </Card>

      <!-- Last on the page, after the numbers it is written from. Only the owner has one. -->
      <ActivityFeedbackCard v-if="isOwner" :activity-id="activity.id" />
    </template>
  </div>
</template>
