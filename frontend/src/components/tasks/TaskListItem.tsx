import { MouseEvent, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  beginGlobalDragInteraction,
  getCalendarDropTargetFromPoint,
  getCalendarTaskPreviewSize,
} from '../../utils/calendarDrop'
import { getTaskColor } from '../../utils/taskColors'

type TaskListItemProps = {
  title: string
  meta: string
  theme: 'dark' | 'light'
  onClick?: () => void
  onCalendarDrop?: (newStartTime: Date) => void
  onContextMenu?: (e: MouseEvent) => void
  durationMinutes?: number
  isFixed?: boolean
  previewColorIndex?: number
}

const TaskListItem = ({
  title,
  meta,
  theme,
  onClick,
  onCalendarDrop,
  onContextMenu,
  durationMinutes = 60,
  isFixed = false,
  previewColorIndex = 0,
}: TaskListItemProps) => {
  const [isDragging, setIsDragging] = useState(false)
  const [currentOffset, setCurrentOffset] = useState({ x: 0, y: 0 })
  const [dragPreviewRect, setDragPreviewRect] = useState<{
    left: number
    top: number
    width: number
    height: number
  } | null>(null)
  const suppressClickRef = useRef(false)

  const borderClass = theme === 'dark' ? 'border-slate-700 bg-slate-800' : 'border-slate-300 bg-white'
  const titleClass = theme === 'dark' ? 'text-slate-100' : 'text-slate-900'
  const metaClass = theme === 'dark' ? 'text-slate-400' : 'text-slate-600'
  const previewColorClass = getTaskColor(previewColorIndex, isFixed)

  const handleMouseDown = (e: MouseEvent<HTMLDivElement>) => {
    if (e.button !== 0 || !onCalendarDrop) {
      return
    }

    e.preventDefault()

    const startX = e.clientX
    const startY = e.clientY
    let mouseMoved = false
    let cleanupDragInteraction = () => {}
    let previewAnchorX = 0
    let previewAnchorY = 0

    const handleMouseMove = (moveEvent: globalThis.MouseEvent) => {
      const deltaX = moveEvent.clientX - startX
      const deltaY = moveEvent.clientY - startY
      const distance = Math.sqrt(deltaX * deltaX + deltaY * deltaY)

      if (distance > 3 && !mouseMoved) {
        mouseMoved = true
        suppressClickRef.current = true
        const previewSize = getCalendarTaskPreviewSize(durationMinutes)
        previewAnchorX = previewSize.width / 2
        previewAnchorY = previewSize.height / 2
        setIsDragging(true)
        setDragPreviewRect({
          left: startX - previewAnchorX,
          top: startY - previewAnchorY,
          width: previewSize.width,
          height: previewSize.height,
        })
        cleanupDragInteraction = beginGlobalDragInteraction()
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

      if (mouseMoved) {
        const dropTarget = getCalendarDropTargetFromPoint(upEvent.clientX, upEvent.clientY, {
          anchorOffsetY: previewAnchorY,
        })
        if (dropTarget) {
          onCalendarDrop(dropTarget.startTime)
        }
      }

      setIsDragging(false)
      setCurrentOffset({ x: 0, y: 0 })
      setDragPreviewRect(null)

      if (mouseMoved) {
        window.setTimeout(() => {
          suppressClickRef.current = false
        }, 0)
      }
    }

    document.addEventListener('mousemove', handleMouseMove)
    document.addEventListener('mouseup', handleMouseUp)
  }

  const dragPreview =
    isDragging && dragPreviewRect && typeof document !== 'undefined'
      ? createPortal(
          <div
            className={`fixed select-none rounded-md border-l-[3px] p-2 shadow-2xl ring-2 ring-accent-500 ${previewColorClass}`}
            style={{
              left: `${dragPreviewRect.left}px`,
              top: `${dragPreviewRect.top}px`,
              width: `${dragPreviewRect.width}px`,
              height: `${dragPreviewRect.height}px`,
              transform: `translate(${currentOffset.x}px, ${currentOffset.y}px)`,
              pointerEvents: 'none',
              zIndex: 9999,
              willChange: 'transform',
            }}
          >
            <div>
              <p className="truncate text-xs font-medium">{title}</p>
              <p className="text-[10px] opacity-80">{durationMinutes} min</p>
            </div>
          </div>,
          document.body
        )
      : null

  return (
    <>
      <div
        className={`select-none flex items-center justify-between rounded-lg border px-3 py-2.5 transition-colors hover:border-slate-300 dark:hover:border-slate-600 ${
          onCalendarDrop ? 'cursor-grab active:cursor-grabbing' : 'cursor-pointer'
        } ${borderClass} ${isDragging ? 'pointer-events-none opacity-0' : ''}`}
        role="button"
        tabIndex={0}
        onMouseDown={handleMouseDown}
        onClick={() => {
          if (suppressClickRef.current) {
            suppressClickRef.current = false
            return
          }
          onClick?.()
        }}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            onClick?.()
          }
        }}
        onContextMenu={(e) => {
          e.preventDefault()
          onContextMenu?.(e)
        }}
      >
        <div className="min-w-0">
          <p title={title} className={`line-clamp-3 text-sm font-medium [overflow-wrap:anywhere] ${titleClass}`}>{title}</p>
          <p className={`text-xs ${metaClass}`}>{meta}</p>
        </div>
      </div>

      {dragPreview}
    </>
  )
}

export default TaskListItem
