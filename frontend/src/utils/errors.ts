import { ApiError } from '../api/client'
import { useCalendarStore } from '../store/useCalendarStore'
import { formatSlot, parseTime } from './date'

type TakenSlot = { detail: { start_time: string; end_time: string } }

const isTakenSlot = (body: unknown): body is TakenSlot =>
  typeof (body as TakenSlot | null)?.detail?.start_time === 'string'

/** Whether the server refused because another task has the time */
export const isTakenTime = (error: unknown): boolean => error instanceof ApiError && isTakenSlot(error.body)

/** What to tell the user. A taken time comes with the time of the task that is there. */
export const getErrorMessage = (error: unknown, fallback: string): string => {
  if (error instanceof ApiError && isTakenSlot(error.body)) {
    const { start_time, end_time } = error.body.detail
    const { timeFormat } = useCalendarStore.getState()
    return `${error.message}\n${formatSlot(parseTime(start_time), parseTime(end_time), timeFormat)}`
  }
  return error instanceof Error && error.message ? error.message : fallback
}
