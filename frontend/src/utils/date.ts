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

/** Working hours in minutes of the day. An end at 00:00 is the end of the day, not its start. */
export const getWorkingMinutes = (settings: { work_start_time: string; work_end_time: string }) => {
  const [start, end] = [settings.work_start_time, settings.work_end_time].map((time) => {
    const [hours, minutes] = time.split(':').map(Number)
    return hours * 60 + minutes
  })
  return { start, end: end || 24 * 60 }
}

/** Whether any part of the hour is working time */
export const isWorkingHour = (
  hour: number,
  settings: { work_start_time: string; work_end_time: string }
): boolean => {
  const { start, end } = getWorkingMinutes(settings)
  return (hour + 1) * 60 > start && hour * 60 < end
}

/** A time in the working hours that has not passed, on the given day or the next one that has room. */
export const getSuggestedStart = (
  firstDay: Date,
  minutes: number,
  settings: { work_start_time: string; work_end_time: string; weekend_days: number[] } | null
): Date => {
  const now = new Date()
  const working = settings ? getWorkingMinutes(settings) : { start: 9 * 60, end: 24 * 60 }
  const first = new Date(Math.max(firstDay.getTime(), new Date(now).setHours(0, 0, 0, 0)))
  const at = (offset: number, minute: number) =>
    new Date(first.getFullYear(), first.getMonth(), first.getDate() + offset, 0, minute)

  for (let offset = 0; offset < 14; offset++) {
    const day = at(offset, 0)
    const isToday = formatDate(day) === formatDate(now)
    const soon = Math.floor((now.getHours() * 60 + now.getMinutes()) / 15 + 1) * 15
    const start = isToday ? Math.max(working.start, soon) : working.start
    const isDayOff = settings?.weekend_days.includes((day.getDay() + 6) % 7)
    if (!isDayOff && start + minutes <= working.end) return at(offset, start)
  }
  return at(1, working.start) // Too long for the working hours, or no working days
}

/** Midnight of the Monday of the given week */
export const getMonday = (date: Date): Date => {
  const daysSinceMonday = (date.getDay() + 6) % 7
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() - daysSinceMonday)
}

/** The same for a time of day such as "14:15" or "14:15:00" */
export const formatTimeOfDay = (time: string, timeFormat: '12h' | '24h'): string =>
  formatClock(new Date(`2000-01-01T${time}`), timeFormat)

/** Such as "Jan 5", with the year unless it is this one */
const formatShortDay = (day: string): string => {
  const date = new Date(`${day}T00:00:00`)
  const year = date.getFullYear() === new Date().getFullYear() ? undefined : 'numeric'
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year })
}

/** Such as "14:15" or "02:15 PM" */
export const formatClock = (date: Date, timeFormat: '12h' | '24h'): string =>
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
