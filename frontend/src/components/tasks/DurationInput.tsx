const MAX_MINUTES = 24 * 60

type DurationInputProps = {
  id: string
  value: number | null // null while the field is empty
  onChange: (minutes: number | null) => void
  className: string
}

/** Minutes of a task. It may be empty while the user types, but the form is not sent like that. */
const DurationInput = ({ id, value, onChange, className }: DurationInputProps) => (
  <input
    id={id}
    type="number"
    value={value ?? ''}
    onChange={(e) => onChange(e.target.value === '' ? null : parseInt(e.target.value))}
    min={1}
    max={MAX_MINUTES}
    required
    className={className}
  />
)

export default DurationInput
