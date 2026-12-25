import { MouseEvent } from 'react'

export const HOUR_HEIGHT = 64

type TimeGridProps = {
  hours: number[]
  disabled?: boolean
  isWorkingHour: (hour: number) => boolean
  onTimeSlotClick?: (e: MouseEvent, hour: number, minute: number) => void
}

/** The empty hour cells of one day */
const TimeGrid = ({ hours, disabled = false, isWorkingHour, onTimeSlotClick }: TimeGridProps) => (
  <>
    {hours.map((hour) => (
      <div
        key={hour}
        style={{ height: HOUR_HEIGHT }}
        className={`border-t border-slate-200 dark:border-slate-800 ${
          isWorkingHour(hour) ? '' : 'bg-off-hours'
        } ${disabled ? '' : 'cursor-pointer hover:bg-accent-50 dark:hover:bg-accent-950/60'}`}
        onClick={(e) => !disabled && onTimeSlotClick?.(e, hour, 0)}
        onContextMenu={(e) => {
          e.preventDefault()
          if (!disabled) onTimeSlotClick?.(e, hour, 0)
        }}
      />
    ))}
  </>
)

export default TimeGrid
