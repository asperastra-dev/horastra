import { Task } from '../../types/task'

const BARS = 9

type DayDialProps = {
  day: string // YYYY-MM-DD
  tasks: Task[]
  dailyHours: number // All bars are lit at this many hours
}

/** How full a day is. Recurring tasks are not counted, as in the limit from the settings. */
const DayDial = ({ day, tasks, dailyHours }: DayDialProps) => {
  const minutes = tasks
    .filter((task) => !task.recurring_template_id && task.start_time?.startsWith(day))
    .reduce((sum, task) => sum + task.duration_minutes, 0)
  const hours = Math.round(minutes / 6) / 10
  const limit = dailyHours * 60
  const isOver = minutes > limit
  // On a day over the limit all bars are lit, and the taller ones are the part above it
  const lit = minutes ? Math.max(1, Math.min(BARS, Math.round((minutes / limit) * BARS))) : 0
  const within = isOver ? Math.min(BARS - 1, Math.round((limit / minutes) * BARS)) : BARS
  const getBarClass = (index: number) => (index >= within ? 'over' : index < lit ? 'on' : '')

  return (
    <span className="flex basis-full justify-center" title={`${hours} h of tasks, ${isOver ? 'over the limit of' : 'the limit is'} ${dailyHours} h`}>
      <span className="dial" aria-hidden="true">
        {Array.from({ length: BARS }, (_, index) => <i key={index} className={getBarClass(index)} />)}
      </span>
      <span className="sr-only">{`${hours} of ${dailyHours} hours planned${isOver ? ', over the limit' : ''}`}</span>
    </span>
  )
}

export default DayDial
