/**
 * A run's kilometres: pace, heart rate and climb of each, worked out on the
 * server from the GPS track. Only the run's owner can read them.
 */
import { useQuery } from '@tanstack/vue-query'
import { computed, toValue, type MaybeRefOrGetter } from 'vue'

import type { Schemas } from '@/types'

import { apiFetch } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'

/** One kilometre, or the shorter remainder at the end. */
export interface RunSplit {
  number: number
  distanceM: number
  /** Seconds per kilometre, long stops left out. */
  paceS: number
  averageHr: number | null
  netElevationM: number | null
  /** The GPS dropped out in here, so the pace may be off. */
  gpsGap: boolean
}

export interface RunSplits {
  splits: RunSplit[]
  /** Number of the fastest and slowest whole kilometre; null with nothing to compare. */
  fastest: number | null
  slowest: number | null
  /** Seconds of the run the GPS track misses at either end. */
  missingStartS: number
  missingEndS: number
}

/**
 * @param activityId - One of the user's own runs.
 * @param signal - Optional abort signal.
 * @returns The run's kilometres; none for anything but a run of at least one kilometre.
 */
export async function fetchRunSplits(activityId: number, signal?: AbortSignal): Promise<RunSplits> {
  const dto = await apiFetch<Schemas['RunSplitsOut']>(`/run_splits/activities/${activityId}`, {
    signal,
  })
  return {
    splits: dto.splits.map((split) => ({
      number: split.number,
      distanceM: split.distance_m,
      paceS: split.pace_s_per_km,
      averageHr: split.average_hr,
      netElevationM: split.net_elevation_m,
      gpsGap: split.gps_gap,
    })),
    fastest: dto.fastest,
    slowest: dto.slowest,
    missingStartS: dto.missing_start_s ?? 0,
    missingEndS: dto.missing_end_s ?? 0,
  }
}

/** @param activityId - The run. */
export function useRunSplitsQuery(activityId: MaybeRefOrGetter<number>) {
  return useQuery({
    queryKey: computed(() => queryKeys.runSplits.activity(toValue(activityId))),
    queryFn: ({ signal }) => fetchRunSplits(toValue(activityId), signal),
  })
}
