export type CalendarDropTarget = {
  startTime: Date
  hour: number
  minute: number
}

const PIXELS_PER_HOUR = 64
const MINUTES_PER_HOUR = 60
const SNAP_MINUTES = 15

const parseLocalDate = (value: string): Date | null => {
  const [year, month, day] = value.split('-').map(Number)
  if (!year || !month || !day) {
    return null
  }

  return new Date(year, month - 1, day)
}

export const getCalendarDropTargetFromPoint = (
  clientX: number,
  clientY: number,
  options?: {
    anchorOffsetY?: number
  }
): CalendarDropTarget | null => {
  if (typeof document === 'undefined') {
    return null
  }

  const elementUnderCursor = document.elementFromPoint(clientX, clientY)
  const dayColumn = elementUnderCursor?.closest('[data-day-index][data-date]')
  if (!(dayColumn instanceof HTMLElement)) {
    return null
  }

  const timeGrid = dayColumn.querySelector('[data-time-grid="true"]')
  if (!(timeGrid instanceof HTMLElement)) {
    return null
  }

  const dateValue = dayColumn.getAttribute('data-date')
  if (!dateValue) {
    return null
  }

  const baseDate = parseLocalDate(dateValue)
  if (!baseDate) {
    return null
  }

  const visibleStartHour = Number(timeGrid.getAttribute('data-visible-start-hour') || '0')
  const visibleEndHour = Number(timeGrid.getAttribute('data-visible-end-hour') || '24')
  const rect = timeGrid.getBoundingClientRect()
  const contentHeight = Math.max(timeGrid.scrollHeight, rect.height)
  const anchorOffsetY = options?.anchorOffsetY ?? 0
  const contentY = timeGrid.scrollTop + clientY - rect.top - anchorOffsetY
  const clampedY = Math.max(0, Math.min(contentHeight - 1, contentY))
  const absoluteMinutes =
    visibleStartHour * MINUTES_PER_HOUR + (clampedY / PIXELS_PER_HOUR) * MINUTES_PER_HOUR
  const snappedMinutes = Math.floor(absoluteMinutes / SNAP_MINUTES) * SNAP_MINUTES
  const latestVisibleMinute = Math.max(
    visibleStartHour * MINUTES_PER_HOUR,
    visibleEndHour * MINUTES_PER_HOUR - SNAP_MINUTES
  )
  const clampedMinutes = Math.max(
    visibleStartHour * MINUTES_PER_HOUR,
    Math.min(latestVisibleMinute, snappedMinutes)
  )

  const hour = Math.floor(clampedMinutes / MINUTES_PER_HOUR)
  const minute = clampedMinutes % MINUTES_PER_HOUR
  const startTime = new Date(baseDate)
  startTime.setHours(hour, minute, 0, 0)

  return { startTime, hour, minute }
}

export const isBacklogDropTargetFromPoint = (clientX: number, clientY: number): boolean => {
  if (typeof document === 'undefined') {
    return false
  }

  const elementUnderCursor = document.elementFromPoint(clientX, clientY)
  return !!elementUnderCursor?.closest('[data-backlog-drop="true"]')
}

export const getCalendarTaskPreviewSize = (durationMinutes: number) => {
  const safeDuration = Math.max(1, durationMinutes)
  const fallbackWidth = 148

  if (typeof document === 'undefined') {
    return {
      width: fallbackWidth,
      height: Math.max((safeDuration / MINUTES_PER_HOUR) * PIXELS_PER_HOUR, 32),
    }
  }

  const firstDayColumn = document.querySelector('[data-day-index]')
  const width =
    firstDayColumn instanceof HTMLElement
      ? Math.max(108, firstDayColumn.getBoundingClientRect().width - 8)
      : fallbackWidth

  return {
    width,
    height: Math.max((safeDuration / MINUTES_PER_HOUR) * PIXELS_PER_HOUR, 32),
  }
}

export const beginGlobalDragInteraction = () => {
  if (typeof document === 'undefined') {
    return () => {}
  }

  const body = document.body
  const html = document.documentElement
  const previous = {
    bodyUserSelect: body.style.userSelect,
    htmlUserSelect: html.style.userSelect,
    bodyCursor: body.style.cursor,
  }

  body.style.userSelect = 'none'
  html.style.userSelect = 'none'
  body.style.cursor = 'grabbing'

  return () => {
    body.style.userSelect = previous.bodyUserSelect
    html.style.userSelect = previous.htmlUserSelect
    body.style.cursor = previous.bodyCursor
  }
}
