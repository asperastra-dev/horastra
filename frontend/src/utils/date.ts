// The API works with local time and no timezone, so toISOString() must not be
// used here: it converts to UTC and can shift the date.

const pad = (value: number) => String(value).padStart(2, '0')

/** YYYY-MM-DD */
export const formatDate = (date: Date): string =>
  `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`

/** YYYY-MM-DD HH:MM:SS */
export const formatDateTime = (date: Date): string =>
  `${formatDate(date)} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`

/** The backend sends "YYYY-MM-DD HH:MM:SS" in local time */
export const parseTime = (value: string): Date => new Date(value.replace(' ', 'T'))

/** Whether any part of the time lies on the day, given as YYYY-MM-DD */
export const touchesDay = (start: Date, end: Date, day: string): boolean => {
  const midnight = new Date(`${day}T00:00:00`)
  return formatDate(start) === day || (start < midnight && end > midnight)
}

/** Midnight of the Monday of the given week */
export const getMonday = (date: Date): Date => {
  const daysSinceMonday = (date.getDay() + 6) % 7
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() - daysSinceMonday)
}

const formatShortDay = (day: string): string =>
  new Date(`${day}T00:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })

const formatClock = (date: Date, timeFormat: '12h' | '24h'): string =>
  date.toLocaleTimeString('en-US', {
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: timeFormat === '12h' ? 'h12' : 'h23',
  })

/** Such as "Wed, Dec 23, 14:15 – 14:45" */
export const formatSlot = (start: Date, end: Date, timeFormat: '12h' | '24h'): string => {
  const day = start.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })
  return `${day}, ${formatClock(start, timeFormat)} – ${formatClock(end, timeFormat)}`
}

/** What to tell when a task is planned outside its own limits. Empty when it fits. */
export const getLimitWarning = (task: {
  title: string
  start_time?: string | null
  not_before?: string | null
  deadline?: string | null
}): string => {
  const day = task.start_time?.slice(0, 10)
  if (!day) return ''
  if (task.not_before && day < task.not_before) {
    return `"${task.title}" is planned before its "Not before" date, ${formatShortDay(task.not_before)}`
  }
  if (task.deadline && day > task.deadline) {
    return `"${task.title}" is planned after its deadline, ${formatShortDay(task.deadline)}`
  }
  return ''
}

/** The days a task may be done on, such as "from Jan 5, due Jan 20". Empty without limits. */
export const formatDateLimits = (task: { not_before?: string | null; deadline?: string | null }): string =>
  [
    task.not_before && `from ${formatShortDay(task.not_before)}`,
    task.deadline && `due ${formatShortDay(task.deadline)}`,
  ]
    .filter(Boolean)
    .join(', ')
