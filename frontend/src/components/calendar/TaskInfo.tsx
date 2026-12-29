import { useEffect, useLayoutEffect, useRef, useState } from 'react'

import { Task } from '../../types/task'
import { formatDateLimits } from '../../utils/date'
import { formatReminder } from '../../utils/reminders'

type TaskInfoProps = {
  task: Task
  x: number // Where the task was pressed
  y: number
  theme: 'dark' | 'light'
  formatTime: (dateString: string) => string
  onClose: () => void
}

const EDGE = 8 // Pixels to keep between the popup and the window edge

/** Details of a task. A press anywhere else or Escape closes it. */
const TaskInfo = ({ task, x, y, theme, formatTime, onClose }: TaskInfoProps) => {
  const popupRef = useRef<HTMLDivElement>(null)
  const onCloseRef = useRef(onClose)
  onCloseRef.current = onClose
  const [position, setPosition] = useState({ left: x + 15, top: y + 10 })

  useLayoutEffect(() => {
    if (!popupRef.current) return
    const { offsetWidth, offsetHeight } = popupRef.current
    setPosition({
      left: Math.max(EDGE, Math.min(x + 15, window.innerWidth - offsetWidth - EDGE)),
      top: Math.max(EDGE, Math.min(y + 10, window.innerHeight - offsetHeight - EDGE)),
    })
  }, [x, y])

  useEffect(() => {
    const handleMouseDown = (e: globalThis.MouseEvent) => {
      const target = e.target as HTMLElement
      if (popupRef.current?.contains(target)) return
      onCloseRef.current()
      if (!target.closest('[data-time-grid]')) return
      // This press only closes the details, it must not open the form for a new task as well
      const ignore = (click: globalThis.MouseEvent) => click.stopPropagation()
      document.addEventListener('click', ignore, true)
      const stop = () => window.setTimeout(() => document.removeEventListener('click', ignore, true))
      document.addEventListener('mouseup', stop, { capture: true, once: true })
    }
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      e.preventDefault()
      onCloseRef.current()
    }
    // While capturing, because tasks and the calendar stop some of these events
    document.addEventListener('mousedown', handleMouseDown, true)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handleMouseDown, true)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [])

  return (
    <div
      ref={popupRef}
      role="dialog"
      aria-label={task.title}
      className={`fixed z-50 w-80 rounded-lg border p-4 shadow-2xl ${
        theme === 'dark'
          ? 'bg-slate-800 border-slate-700 text-slate-100'
          : 'bg-white border-slate-300 text-slate-900'
      }`}
      style={position}
      onClick={(e) => e.stopPropagation()}
    >
      <div className="space-y-2">
        <div className="flex items-start justify-between">
          <h3 className="min-w-0 text-base font-semibold [overflow-wrap:anywhere]">{task.title}</h3>
          {task.is_fixed && (
            <span
              className={`text-xs px-2 py-0.5 rounded ${
                theme === 'dark' ? 'bg-amber-900/30 text-amber-400' : 'bg-amber-100 text-amber-700'
              }`}
            >
              Fixed
            </span>
          )}
        </div>

        {task.description && (
          <p className={`text-sm [overflow-wrap:anywhere] ${theme === 'dark' ? 'text-slate-400' : 'text-slate-600'}`}>
            {task.description}
          </p>
        )}

        <div className={`text-xs space-y-1 ${theme === 'dark' ? 'text-slate-400' : 'text-slate-600'}`}>
          {task.start_time && task.end_time && (
            <div>
              <span className="font-medium">Time: </span>
              {formatTime(task.start_time)} - {formatTime(task.end_time)}
            </div>
          )}
          {task.duration_minutes && (
            <div>
              <span className="font-medium">Duration: </span>
              {Math.floor(task.duration_minutes / 60)}h {task.duration_minutes % 60}m
            </div>
          )}
          {formatDateLimits(task) && (
            <div>
              <span className="font-medium">Limits: </span>
              {formatDateLimits(task)}
            </div>
          )}
          {task.reminder_minutes != null && (
            <div>
              <span className="font-medium">Reminder: </span>
              {formatReminder(task.reminder_minutes)}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export default TaskInfo
