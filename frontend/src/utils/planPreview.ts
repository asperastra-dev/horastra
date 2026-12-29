import { AIPlanAction } from '../types/ai'
import { Task } from '../types/task'
import { parseTime } from './date'

/** A block the calendar shows for a change that is not applied yet */
export interface PreviewBlock {
  key: string
  title: string
  start: Date
  minutes: number
}

export interface PlanPreview {
  blocks: PreviewBlock[]
  replacedTaskIds: Set<number> // Tasks that will leave their place
}

const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

/** What the actions would change in the week that starts on the given Monday. */
export const getPlanPreview = (
  actions: AIPlanAction[],
  tasks: Task[],
  monday: Date
): PlanPreview => {
  const blocks: PreviewBlock[] = []
  const replacedTaskIds = new Set<number>()

  actions.forEach((action, index) => {
    if (action.type === 'create_task') {
      const { title, start_time: start, duration_minutes: minutes } = action.task
      if (start) blocks.push({ key: `${index}`, title, start: parseTime(start), minutes })
    }

    if (action.type === 'update_task') {
      const task = tasks.find((item) => item.id === action.task_id)
      const { status, start_time: newStart, duration_minutes: newMinutes, title } = action.set
      const start = newStart ?? task?.start_time
      const minutes = newMinutes ?? task?.duration_minutes
      const staysScheduled = status !== 'backlog' && status !== 'done'
      if (staysScheduled && !newStart && !newMinutes) return // Only its text changes

      replacedTaskIds.add(action.task_id)
      if (staysScheduled && start && minutes) {
        blocks.push({
          key: `${index}`,
          title: title ?? task?.title ?? `Task #${action.task_id}`,
          start: parseTime(start),
          minutes,
        })
      }
    }

    if (action.type === 'delete_task') replacedTaskIds.add(action.task_id)

    if (action.type === 'delete_recurring') {
      const tomorrow = new Date()
      tomorrow.setHours(24, 0, 0, 0)
      for (const task of tasks) {
        const isFuture = task.start_time && parseTime(task.start_time) >= tomorrow
        if (task.recurring_template_id === action.template_id && isFuture) replacedTaskIds.add(task.id)
      }
    }

  })

  // Last, because the app skips a day on which something else that stays has the time
  const isTaken = (start: Date, minutes: number) => {
    const end = new Date(start.getTime() + minutes * 60000)
    return (
      tasks.some(
        (task) =>
          task.status === 'scheduled' &&
          !replacedTaskIds.has(task.id) &&
          task.start_time &&
          task.end_time &&
          parseTime(task.start_time) < end &&
          parseTime(task.end_time) > start
      ) ||
      blocks.some((block) => block.start < end && block.start.getTime() + block.minutes * 60000 > start.getTime())
    )
  }

  actions.forEach((action, index) => {
    if (action.type === 'create_recurring') {
      const { title, time, duration_minutes: minutes, days } = action.template
      const [hour, minute] = time.split(':').map(Number)
      const today = new Date()
      today.setHours(0, 0, 0, 0)
      DAY_NAMES.forEach((name, offset) => {
        const start = new Date(monday)
        start.setDate(start.getDate() + offset)
        start.setHours(hour, minute, 0, 0)
        const isItsDay = start >= today && (days.includes('Daily') || days.includes(name))
        if (isItsDay && !isTaken(start, minutes)) {
          blocks.push({ key: `${index}-${name}`, title, start, minutes })
        }
      })
    }
  })

  return { blocks, replacedTaskIds }
}

/** When the tasks of the plan start, the earliest first. */
export const getPlannedStarts = (actions: AIPlanAction[]): Date[] =>
  actions
    .map((action) => {
      if (action.type === 'create_task') return action.task.start_time
      return action.type === 'update_task' ? action.set.start_time : null
    })
    .filter((start): start is string => Boolean(start))
    .map(parseTime)
    .sort((a, b) => a.getTime() - b.getTime())
