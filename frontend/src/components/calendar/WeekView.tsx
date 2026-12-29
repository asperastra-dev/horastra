import { MouseEvent, useEffect, useRef, useState } from 'react'

import DayColumn from './DayColumn'
import DayDial from './DayDial'
import { HOUR_HEIGHT } from './TimeGrid'
import { getOpenTurn, useAIStore } from '../../store/useAIStore'
import { useCalendarStore } from '../../store/useCalendarStore'
import { useTaskStore } from '../../store/useTaskStore'
import { useUIStore } from '../../store/useUIStore'
import { Task } from '../../types/task'
import { formatDate, isWorkingHour, parseTime, touchesDay } from '../../utils/date'
import { getPlanPreview } from '../../utils/planPreview'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const WEEK_COLUMNS = 'grid grid-cols-[3.75rem_repeat(7,minmax(0,1fr))]'
const DAY_COLUMNS = 'grid grid-cols-[3.75rem_minmax(0,1fr)]'

type WeekViewProps = {
  theme: 'dark' | 'light'
  timeFormat: '12h' | '24h'
  focusedDay: string | null // Shows this day alone
  onOpenDay: (day: string) => void
  onDayContextMenu?: (e: MouseEvent, day: string) => void
  onTaskContextMenu?: (e: MouseEvent, taskId: string, taskTitle: string) => void
  onTimeSlotClick?: (date: Date, hour: number, minute: number) => void
  onTimeSlotContextMenu?: (e: MouseEvent, date: Date, hour: number, minute: number) => void
  onDragTask?: (taskId: string, newStartTime: Date) => void
  onDropToBacklog?: (taskId: string) => void
}

const formatHour = (hour: number, timeFormat: '12h' | '24h'): string =>
  timeFormat === '12h'
    ? `${hour % 12 || 12} ${hour >= 12 ? 'PM' : 'AM'}`
    : `${hour.toString().padStart(2, '0')}:00`

const WeekView = ({
  theme,
  timeFormat,
  focusedDay,
  onOpenDay,
  onDayContextMenu,
  onTaskContextMenu,
  onTimeSlotClick,
  onTimeSlotContextMenu,
  onDragTask,
  onDropToBacklog,
}: WeekViewProps) => {
  const { scheduledTasks, currentWeek, settings, hideNonWorkingHours } = useCalendarStore()
  const allTasks = useTaskStore((state) => state.tasks)
  const design = useUIStore((state) => state.design)
  const openTurn = useAIStore((state) => (state.isOpen ? getOpenTurn(state) : null))
  const [draggedTaskId, setDraggedTaskId] = useState<string | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)

  const week = DAYS.map((label, index) => {
    const date = new Date(currentWeek)
    date.setDate(date.getDate() + index)
    return { label, date, key: formatDate(date) }
  })
  const days = focusedDay ? week.filter((day) => day.label === focusedDay) : week
  const columns = focusedDay ? DAY_COLUMNS : WEEK_COLUMNS
  const today = formatDate(new Date())

  const tasksByDay: Record<string, Task[]> = {}
  for (const { key } of days) {
    // A task that runs past midnight is shown on both days
    tasksByDay[key] = scheduledTasks.filter(
      ({ start_time: start, end_time: end }) =>
        start && touchesDay(parseTime(start), parseTime(end ?? start), key)
    )
  }

  const preview =
    openTurn &&
    getPlanPreview(
      openTurn.plan.actions.filter((_, index) => openTurn.selected.includes(index)),
      [...scheduledTasks, ...allTasks],
      currentWeek
    )

  let hours = Array.from({ length: 24 }, (_, hour) => hour)
  if (hideNonWorkingHours && settings) {
    const working = hours.filter((hour) => isWorkingHour(hour, settings))
    if (working.length) hours = working
  }

  // Open the calendar an hour before now instead of at midnight
  const firstHour = hours[0]
  useEffect(() => {
    if (!scrollRef.current) return
    scrollRef.current.scrollTop = (new Date().getHours() - 1 - firstHour) * HOUR_HEIGHT
  }, [firstHour])

  const openTurnId = openTurn?.id
  useEffect(() => {
    if (openTurnId === undefined) return
    scrollRef.current?.querySelector('[data-plan-preview]')?.scrollIntoView({ block: 'nearest' })
  }, [openTurnId])

  return (
    <div ref={scrollRef} className="custom-scrollbar h-full overflow-auto">
      <div className={focusedDay ? '' : 'min-w-[760px]'}>
        {/* The header names the day in the single-day view */}
        {!focusedDay && (
          <div
            className={`${WEEK_COLUMNS} sticky top-0 z-30 border-b border-slate-200 bg-surface dark:border-slate-800`}
          >
            <div />
            {days.map(({ label, date, key }) => (
              <button
                key={key}
                title={`Open ${label}`}
                onClick={() => onOpenDay(label)}
                onContextMenu={(e) => {
                  e.preventDefault()
                  onDayContextMenu?.(e, label)
                }}
                className="flex flex-wrap items-center justify-center gap-x-2 gap-y-1.5 py-2 hover:bg-slate-100 dark:hover:bg-slate-900"
              >
                <span className="text-sm text-slate-600 dark:text-slate-400">{label}</span>
                <span
                  className={`flex h-8 w-8 items-center justify-center rounded-day text-lg font-semibold ${
                    key === today ? 'bg-accent-700 text-on-accent' : ''
                  }`}
                >
                  {date.getDate()}
                </span>
                {design === 'panel' && settings && (
                  <DayDial day={key} tasks={tasksByDay[key]} dailyHours={settings.daily_task_hours} />
                )}
              </button>
            ))}
          </div>
        )}

        <div className={columns}>
          <div>
            {hours.map((hour, index) => (
              <div
                key={hour}
                style={{ height: HOUR_HEIGHT }}
                className="pr-2 text-right font-numeric text-xs tabular-nums text-slate-500 dark:text-slate-400"
              >
                <span className={`relative ${index === 0 ? '' : '-top-2'}`}>
                  {formatHour(hour, timeFormat)}
                </span>
              </div>
            ))}
          </div>
          {days.map(({ date, key }) => (
            <DayColumn
              key={key}
              date={date}
              hours={hours}
              theme={theme}
              timeFormat={timeFormat}
              tasks={tasksByDay[key]}
              preview={preview}
              onTaskContextMenu={onTaskContextMenu}
              onTimeSlotClick={onTimeSlotClick}
              onTimeSlotContextMenu={onTimeSlotContextMenu}
              onDragTask={onDragTask}
              onDropToBacklog={onDropToBacklog}
              draggedTaskId={draggedTaskId}
              onDragStart={setDraggedTaskId}
              onDragEnd={() => setDraggedTaskId(null)}
            />
          ))}
        </div>
      </div>
    </div>
  )
}

export default WeekView
