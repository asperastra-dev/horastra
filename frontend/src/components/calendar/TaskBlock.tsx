import { MouseEvent, useState } from 'react'
import { createPortal } from 'react-dom'
import { Lock, Repeat } from 'lucide-react'
import { Task } from '../../types/task'
import { getTaskColor } from '../../utils/taskColors'
import TaskInfo from './TaskInfo'
import { formatClock, parseTime } from '../../utils/date'
import {
  beginGlobalDragInteraction,
  getCalendarDropTargetFromPoint,
  isBacklogDropTargetFromPoint,
} from '../../utils/calendarDrop'

type TaskBlockProps = {
  task: Task
  timeFormat: '12h' | '24h'
  theme?: 'dark' | 'light'
  style?: React.CSSProperties
  onContextMenu?: (e: MouseEvent, taskId: string, taskTitle: string) => void
  onDragTask?: (taskId: string, newStartTime: Date) => void
  onDropToBacklog?: (taskId: string) => void
  isContinued?: boolean // The part after midnight of a task that started the day before
  isDraggedTask?: boolean
  isReplaced?: boolean // The previewed plan moves or removes it
  onDragStart?: (taskId: string) => void
  onDragEnd?: () => void
}

const TaskBlock = ({
  task,
  timeFormat,
  theme = 'dark',
  style,
  onContextMenu,
  onDragTask,
  onDropToBacklog,
  isContinued = false,
  isDraggedTask = false,
  isReplaced = false,
  onDragStart,
  onDragEnd,
}: TaskBlockProps) => {
  const [isDragging, setIsDragging] = useState(false)
  const [showInfo, setShowInfo] = useState(false)
  const [dragStartY, setDragStartY] = useState(0)
  const [dragStartX, setDragStartX] = useState(0)
  const [currentOffset, setCurrentOffset] = useState({ x: 0, y: 0 })
  const [dragPreviewRect, setDragPreviewRect] = useState<{
    left: number
    top: number
    width: number
    height: number
  } | null>(null)

  const formatTime = (dateString: string) => formatClock(parseTime(dateString), timeFormat)

  const isDone = task.status === 'done'
  const canDrag = !isContinued && !isDone && !task.is_fixed && !task.recurring_template_id
  // All repeats of a recurring task share one color
  const colorClass = getTaskColor(task.recurring_template_id ?? task.id, task.is_fixed)

  const heightPx = style?.height ? parseFloat(style.height.toString()) : 0
  const isVerySmall = heightPx < 25
  const isSmall = heightPx >= 25 && heightPx < 40
  const isMedium = heightPx >= 40 && heightPx < 60
  const isLarge = heightPx >= 60

  const paddingClass = isVerySmall ? 'p-0.5' : isSmall ? 'p-1' : 'px-2 py-1.5'
  const baseBlockClass = `rounded-md border-l-[3px] overflow-hidden ${colorClass} ${paddingClass} ${isDone ? 'line-through opacity-50' : isReplaced ? 'opacity-40' : ''}`
  const idleBlockClass = canDrag
    ? 'cursor-grab hover:shadow-md z-10 transition-all'
    : 'cursor-default hover:shadow-md z-10 transition-all'
  const dragOverlayClass =
    'cursor-grabbing scale-105 z-[9999] shadow-2xl ring-2 ring-accent-500 pointer-events-none transition-none'

  const marks = (
    <>
      {task.recurring_template_id && <Repeat className="h-3 w-3 flex-shrink-0 opacity-70" aria-label="Recurring" />}
      {task.is_fixed && <Lock className="h-3 w-3 flex-shrink-0 opacity-70" aria-label="Fixed" />}
    </>
  )

  const renderTaskContent = () => (
    <>
      {isVerySmall && (
        <div className="flex h-full items-center gap-0.5">
          {marks}
          <p className="truncate text-[10px] font-medium leading-tight">{task.title}</p>
        </div>
      )}

      {isSmall && (
        <div className="flex h-full items-center justify-between gap-1">
          <div className="flex min-w-0 flex-1 items-center gap-0.5">
            {marks}
            <p className="truncate text-[11px] font-medium">{task.title}</p>
          </div>
          {task.start_time && (
            <span className="whitespace-nowrap text-[10px] opacity-80">
              {formatTime(task.start_time)}
            </span>
          )}
        </div>
      )}

      {isMedium && (
        <>
          <div className="flex items-center gap-1">
            {marks}
            <p className="flex-1 truncate text-[13px] font-semibold leading-tight">{task.title}</p>
          </div>
          {task.start_time && task.end_time && (
            <div className="flex items-center gap-1 text-[11px] opacity-90">
              <span className="truncate">{formatTime(task.start_time)}</span>
              {task.duration_minutes && (
                <span className="whitespace-nowrap opacity-75">{task.duration_minutes} min</span>
              )}
            </div>
          )}
        </>
      )}

      {isLarge && (
        <>
          <div className="flex items-center gap-1">
            {marks}
            <p className="flex-1 truncate text-[13px] font-semibold leading-tight">{task.title}</p>
          </div>
          {task.start_time && task.end_time && (
            <p className="truncate text-[11px] opacity-90">
              {formatTime(task.start_time)} - {formatTime(task.end_time)}
            </p>
          )}
          {task.duration_minutes && (
            <p className="truncate text-[11px] opacity-75">{task.duration_minutes} min</p>
          )}
        </>
      )}
    </>
  )

  const handleMouseDown = (e: MouseEvent<HTMLDivElement>) => {
    if (e.button !== 0) return

    if (!canDrag) {
      setDragStartX(e.clientX)
      setDragStartY(e.clientY)
      setShowInfo(true)
      return
    }

    e.preventDefault()
    e.stopPropagation()

    const blockRect = e.currentTarget.getBoundingClientRect()
    const startX = e.clientX
    const startY = e.clientY
    const pointerOffsetY = startY - blockRect.top
    setDragStartY(startY)
    setDragStartX(startX)
    setShowInfo(false)

    let mouseMoved = false
    let cleanupDragInteraction = () => {}

    const handleMouseMove = (moveEvent: globalThis.MouseEvent) => {
      const deltaX = moveEvent.clientX - startX
      const deltaY = moveEvent.clientY - startY
      const distance = Math.sqrt(deltaX * deltaX + deltaY * deltaY)

      if (distance > 3 && !mouseMoved) {
        mouseMoved = true
        setIsDragging(true)
        setDragPreviewRect({
          left: blockRect.left,
          top: blockRect.top,
          width: blockRect.width,
          height: blockRect.height,
        })
        cleanupDragInteraction = beginGlobalDragInteraction()
        onDragStart?.(task.id.toString())
      }

      if (mouseMoved) {
        moveEvent.preventDefault()
        requestAnimationFrame(() => {
          setCurrentOffset({ x: deltaX, y: deltaY })
        })
      }
    }

    const handleMouseUp = (upEvent: globalThis.MouseEvent) => {
      document.removeEventListener('mousemove', handleMouseMove)
      document.removeEventListener('mouseup', handleMouseUp)
      cleanupDragInteraction()

      if (!mouseMoved) {
        setDragStartX(startX)
        setDragStartY(startY)
        setShowInfo(true)
        setIsDragging(false)
        setCurrentOffset({ x: 0, y: 0 })
        setDragPreviewRect(null)
        onDragEnd?.()
        return
      }

      let handledDrop = false
      if (onDragTask) {
        const dropTarget = getCalendarDropTargetFromPoint(upEvent.clientX, upEvent.clientY, {
          anchorOffsetY: pointerOffsetY,
        })
        if (dropTarget) {
          handledDrop = true
          onDragTask(task.id.toString(), dropTarget.startTime)
        }
      }

      if (!handledDrop && onDropToBacklog && isBacklogDropTargetFromPoint(upEvent.clientX, upEvent.clientY)) {
        onDropToBacklog(task.id.toString())
      }

      setIsDragging(false)
      setCurrentOffset({ x: 0, y: 0 })
      setDragPreviewRect(null)
      onDragEnd?.()
    }

    document.addEventListener('mousemove', handleMouseMove)
    document.addEventListener('mouseup', handleMouseUp)
  }

  if (isDraggedTask && !isDragging) {
    return null
  }

  const dragPreview =
    isDragging && dragPreviewRect && typeof document !== 'undefined'
      ? createPortal(
          <div
            className={`fixed ${baseBlockClass} ${dragOverlayClass}`}
            style={{
              left: `${dragPreviewRect.left}px`,
              top: `${dragPreviewRect.top}px`,
              width: `${dragPreviewRect.width}px`,
              height: `${dragPreviewRect.height}px`,
              minHeight: `${Math.max(dragPreviewRect.height, 32)}px`,
              transform: `translate(${currentOffset.x}px, ${currentOffset.y}px)`,
              willChange: 'transform',
            }}
          >
            {renderTaskContent()}
          </div>,
          document.body
        )
      : null

  return (
    <>
      <div
        className={`absolute left-1 right-1 select-none ${baseBlockClass} ${
          isDragging ? 'pointer-events-none opacity-0' : idleBlockClass
        }`}
        style={{
          ...style,
          pointerEvents: isDragging ? 'none' : 'auto',
          willChange: isDragging ? 'opacity' : 'auto',
        }}
        role="button"
        tabIndex={isContinued ? -1 : 0}
        aria-label={`${task.title}, ${task.start_time ? formatTime(task.start_time) : ''}`}
        title={task.title}
        onKeyDown={(e) => {
          if (e.key !== 'Enter' && e.key !== ' ') return
          e.preventDefault()
          const { left, top } = e.currentTarget.getBoundingClientRect()
          setDragStartX(left)
          setDragStartY(top)
          setShowInfo(true)
        }}
        onMouseDown={handleMouseDown}
        onContextMenu={(e) => {
          e.preventDefault()
          e.stopPropagation()
          onContextMenu?.(e, task.id.toString(), task.title)
        }}
        onClick={(e) => {
          e.stopPropagation()
        }}
      >
        {renderTaskContent()}
      </div>

      {dragPreview}

      {showInfo && (
        <TaskInfo
          task={task}
          x={dragStartX}
          y={dragStartY}
          theme={theme}
          formatTime={formatTime}
          onClose={() => setShowInfo(false)}
        />
      )}
    </>
  )
}

export default TaskBlock
