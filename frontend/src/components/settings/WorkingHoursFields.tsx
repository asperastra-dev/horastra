import { SettingsUpdate } from '../../types/calendar'

export type WorkingHours = Pick<
  SettingsUpdate,
  'work_start_time' | 'work_end_time' | 'weekend_days' | 'daily_task_hours'
>

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const DAILY_HOURS = Array.from({ length: 16 }, (_, index) => index + 1)

export const fieldClass =
  'w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:[color-scheme:dark]'

type WorkingHoursFieldsProps = {
  value: WorkingHours
  onChange: (value: WorkingHours) => void
}

const WorkingHoursFields = ({ value, onChange }: WorkingHoursFieldsProps) => {
  const daysOff = value.weekend_days

  const toggleDay = (day: number) => {
    const days = daysOff.includes(day) ? daysOff.filter((item) => item !== day) : [...daysOff, day]
    onChange({ ...value, weekend_days: days.sort((a, b) => a - b) })
  }

  return (
    <>
      <div className="grid grid-cols-2 gap-4">
        <label className="text-sm font-medium">
          Start
          <input
            type="time"
            value={value.work_start_time}
            onChange={(e) => onChange({ ...value, work_start_time: e.target.value })}
            className={`mt-1 ${fieldClass}`}
          />
        </label>
        <label className="text-sm font-medium">
          End
          <input
            type="time"
            value={value.work_end_time}
            onChange={(e) => onChange({ ...value, work_end_time: e.target.value })}
            className={`mt-1 ${fieldClass}`}
          />
        </label>
      </div>
      <div>
        <p className="mb-2 text-sm font-medium">Days off</p>
        <div className="grid grid-cols-7 gap-1.5">
          {WEEKDAYS.map((name, day) => (
            <button
              key={name}
              aria-pressed={daysOff.includes(day)}
              onClick={() => toggleDay(day)}
              className={`rounded-lg border py-2 text-sm ${
                daysOff.includes(day)
                  ? 'border-accent-700 bg-accent-700 text-on-accent'
                  : 'border-slate-300 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800'
              }`}
            >
              {name}
            </button>
          ))}
        </div>
      </div>
      <label className="block text-sm font-medium">
        Tasks per day, at most
        <select
          value={value.daily_task_hours}
          onChange={(e) => onChange({ ...value, daily_task_hours: Number(e.target.value) })}
          className={`mt-1 ${fieldClass}`}
        >
          {DAILY_HOURS.map((hours) => (
            <option key={hours} value={hours}>
              {hours} {hours === 1 ? 'hour' : 'hours'}
            </option>
          ))}
        </select>
        <span className="mt-1 block font-normal text-slate-600 dark:text-slate-400">
          The assistant fills a day up to this before it starts the next one. Recurring tasks are not counted.
        </span>
      </label>
    </>
  )
}

export default WorkingHoursFields
