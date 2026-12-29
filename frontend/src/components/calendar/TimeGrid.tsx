import { MouseEvent } from 'react'

export const HOUR_HEIGHT = 64

type TimeGridProps = {
  hours: number[]
  disabled?: boolean
  isWorkingHour: (hour: number) => boolean
  onTimeSlotClick?: (hour: number, minute: number) => void
  onTimeSlotContextMenu?: (e: MouseEvent, hour: number, minute: number) => void
}

/** The quarter of an hour under the pointer, the same step as when dragging */
const getMinute = (e: MouseEvent): number => {
  const { top } = e.currentTarget.getBoundingClientRect()
  return Math.max(0, Math.min(3, Math.floor(((e.clientY - top) / HOUR_HEIGHT) * 4))) * 15
}

/** The empty hour cells of one day */
const TimeGrid = ({ hours, disabled = false, isWorkingHour, onTimeSlotClick, onTimeSlotContextMenu }: TimeGridProps) => (
  <>
    {hours.map((hour) => (
      <div
        key={hour}
        style={{ height: HOUR_HEIGHT }}
        className={`border-t border-slate-200 dark:border-slate-800 ${
          isWorkingHour(hour) ? '' : 'bg-off-hours'
        } ${disabled ? '' : 'cursor-pointer hover:bg-accent-50 dark:hover:bg-accent-950/60'}`}
        onClick={(e) => !disabled && onTimeSlotClick?.(hour, getMinute(e))}
        onContextMenu={(e) => {
          e.preventDefault()
          if (!disabled) onTimeSlotContextMenu?.(e, hour, getMinute(e))
        }}
      />
    ))}
  </>
)

export default TimeGrid
