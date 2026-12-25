type DateLimitFieldsProps = {
  notBefore: string // YYYY-MM-DD or empty
  deadline: string
  onNotBeforeChange: (value: string) => void
  onDeadlineChange: (value: string) => void
}

const inputClass =
  'w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-accent-500 dark:border-slate-700 dark:bg-slate-800'

/** The first and the last day a task may be done on. The AI keeps to them. */
const DateLimitFields = ({ notBefore, deadline, onNotBeforeChange, onDeadlineChange }: DateLimitFieldsProps) => (
  <div className="grid grid-cols-2 gap-3">
    <label className="text-sm font-medium">
      <span className="mb-1 block">Not before</span>
      <input
        type="date"
        value={notBefore}
        max={deadline || undefined}
        onChange={(e) => onNotBeforeChange(e.target.value)}
        className={inputClass}
      />
    </label>
    <label className="text-sm font-medium">
      <span className="mb-1 block">Deadline</span>
      <input
        type="date"
        value={deadline}
        min={notBefore || undefined}
        onChange={(e) => onDeadlineChange(e.target.value)}
        className={inputClass}
      />
    </label>
  </div>
)

export default DateLimitFields
