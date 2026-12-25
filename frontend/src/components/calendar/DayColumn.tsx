import { CSSProperties, MouseEvent, useEffect, useState } from 'react'

import TaskBlock from './TaskBlock'
import TimeGrid, { HOUR_HEIGHT } from './TimeGrid'
import { Task } from '../../types/task'
import { useCalendarStore } from '../../store/useCalendarStore'
import { formatDate, parseTime, touchesDay } from '../../utils/date'
import { PlanPreview } from '../../utils/planPreview'

const PIXELS_PER_MINUTE = HOUR_HEIGHT / 60

const minutesOfDay = (date: Date): number => date.getHours() * 60 + date.getMinutes()

type DayColumnProps = {
  date: Date
  hours: number[] // Visible hours, without gaps
  theme: 'dark' | 'light'
  timeFormat: '12h' | '24h'
  tasks: Task[]
  preview: PlanPreview | null
  onTaskContextMenu?: (e: MouseEvent, taskId: string, taskTitle: string) => void
  onTimeSlotContextMenu?: (e: MouseEvent, date: Date, hour: number, minute: number) => void
  onDragTask?: (taskId: string, newStartTime: Date) => void
  onDropToBacklog?: (taskId: string) => void
  draggedTaskId?: string | null
  onDragStart?: (taskId: string) => void
  onDragEnd?: () => void
}

const DayColumn = ({
  date,
  hours,
  theme,
  timeFormat,
  tasks,
  preview,
  onTaskContextMenu,
  onTimeSlotContextMenu,
  onDragTask,
  onDropToBacklog,
  draggedTaskId,
  onDragStart,
  onDragEnd,
}: DayColumnProps) => {
  const settings = useCalendarStore((state) => state.settings)
  const showNonWorkingTime = useCalendarStore((state) => state.showNonWorkingTime)
  const [now, setNow] = useState(new Date())

  useEffect(() => {
    const interval = setInterval(() => setNow(new Date()), 60000)
    return () => clearInterval(interval)
  }, [])

  const dateKey = formatDate(date)
  const isToday = dateKey === formatDate(now)
  const isPast = dateKey < formatDate(now)
  const dayIndex = (date.getDay() + 6) % 7 // 0=Monday, 6=Sunday

  const startHour = hours[0]
  const endHour = hours[hours.length - 1] + 1
  const toOffset = (minutes: number) => (minutes - startHour * 60) * PIXELS_PER_MINUTE

  const isWorkingHour = (hour: number): boolean => {
    if (!showNonWorkingTime || !settings) return true
    if (settings.weekend_days.includes(dayIndex)) return false
    return hour >= parseInt(settings.work_start_time) && hour < parseInt(settings.work_end_time)
  }

  // Only the part on this day
  const getBlockStyle = (start: Date, end: Date): CSSProperties => {
    const first = formatDate(start) < dateKey ? 0 : minutesOfDay(start)
    const last = formatDate(end) > dateKey ? 24 * 60 : minutesOfDay(end)
    return {
      top: toOffset(first) + 1,
      height: (last - first) * PIXELS_PER_MINUTE - 2,
      minHeight: 22,
    }
  }

  const getTaskStyle = (task: Task): CSSProperties | undefined => {
    if (!task.start_time || !task.end_time) return undefined
    return getBlockStyle(parseTime(task.start_time), parseTime(task.end_time))
  }

  const previewBlocks = (preview?.blocks ?? [])
    .map((block) => ({ ...block, end: new Date(block.start.getTime() + block.minutes * 60000) }))
    .filter(({ start, end }) => touchesDay(start, end, dateKey))

  const isNowVisible = isToday && now.getHours() >= startHour && now.getHours() < endHour

  return (
    <div
      className="min-w-0 border-l border-slate-200 dark:border-slate-800"
      data-day-index={dayIndex}
      data-date={dateKey}
    >
      <div
        className="relative overflow-hidden"
        data-time-grid="true"
        data-visible-start-hour={startHour}
        data-visible-end-hour={endHour}
      >
        <TimeGrid
          hours={hours}
          disabled={isPast}
          isWorkingHour={isWorkingHour}
          onTimeSlotClick={(e, hour, minute) => onTimeSlotContextMenu?.(e, date, hour, minute)}
        />

        {tasks.map((task) => {
          const style = getTaskStyle(task)
          return style && (
            <TaskBlock
              key={task.id}
              task={task}
              timeFormat={timeFormat}
              theme={theme}
              style={style}
              isContinued={task.start_time!.slice(0, 10) < dateKey}
              onContextMenu={onTaskContextMenu}
              onDragTask={onDragTask}
              onDropToBacklog={onDropToBacklog}
              isDraggedTask={draggedTaskId === task.id.toString()}
              isReplaced={preview?.replacedTaskIds.has(task.id)}
              onDragStart={onDragStart}
              onDragEnd={onDragEnd}
            />
          )
        })}

        {previewBlocks.map(({ key, title, start, end, minutes }) => (
          <div
            key={key}
            data-plan-preview
            style={getBlockStyle(start, end)}
            className="task-preview pointer-events-none absolute left-1 right-1 z-[15] scroll-mb-4 scroll-mt-16 overflow-hidden rounded-md border-2 border-dashed px-2 py-0.5"
          >
            <p className="truncate text-[13px] font-semibold leading-tight">{title}</p>
            {minutes >= 45 && (
              <p className="truncate text-[11px] opacity-90">
                {start.toLocaleTimeString('en-US', {
                  hour: '2-digit',
                  minute: '2-digit',
                  hour12: timeFormat === '12h',
                })}
                , {minutes} min
              </p>
            )}
          </div>
        ))}

        {isNowVisible && (
          <div
            className="pointer-events-none absolute inset-x-0 z-20 h-0.5 bg-now"
            style={{ top: toOffset(minutesOfDay(now)) - 1 }}
          >
            <span className="absolute -left-0.5 -top-[3px] h-2 w-2 rounded-full bg-inherit" />
          </div>
        )}
      </div>
    </div>
  )
}

export default DayColumn
