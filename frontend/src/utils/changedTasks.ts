import type { ChangedTask } from '../services/recurringTemplateService'
import { formatClock, parseTime } from './date'

const MAX_NAMED = 5

/** What to tell before the coming tasks of a recurring task are deleted. Empty when none was changed. */
export const describeChangedTasks = (tasks: ChangedTask[], timeFormat: '12h' | '24h'): string => {
  if (tasks.length === 0) return ''
  const names = tasks.slice(0, MAX_NAMED).map((task) => {
    const start = parseTime(task.start_time)
    const day = start.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })
    return `${day}, ${formatClock(start, timeFormat)}: ${task.title}`
  })
  if (tasks.length > MAX_NAMED) names.push(`and ${tasks.length - MAX_NAMED} more`)
  const count = tasks.length === 1 ? 'a coming task that you have changed' : `${tasks.length} coming tasks that you have changed`
  return `This also deletes ${count}:\n${names.join('\n')}`
}
