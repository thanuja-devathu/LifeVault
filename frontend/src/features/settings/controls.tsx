import { useId } from 'react'
import s from './settings.module.css'

interface ToggleProps {
  label: string
  description?: string
  checked: boolean
  disabled?: boolean
  onChange: (checked: boolean) => void
}

/** Labelled purple switch row; the button itself is the accessible switch. */
export function ToggleRow({ label, description, checked, disabled, onChange }: ToggleProps) {
  const labelId = useId()
  return (
    <div className={s.settingRow}>
      <div className={s.settingText}>
        <div className={s.settingLabel} id={labelId}>
          {label}
        </div>
        {description && <div className={s.settingHint}>{description}</div>}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-labelledby={labelId}
        disabled={disabled}
        className={s.switch}
        onClick={() => onChange(!checked)}
      >
        <span className={s.knob} aria-hidden="true" />
      </button>
    </div>
  )
}

export function SelectRow({
  label,
  description,
  value,
  options,
  onChange,
}: {
  label: string
  description?: string
  value: string
  options: { value: string; label: string; disabled?: boolean }[]
  onChange: (value: string) => void
}) {
  const id = useId()
  return (
    <div className={s.settingRow}>
      <div className={s.settingText}>
        <label className={s.settingLabel} htmlFor={id}>
          {label}
        </label>
        {description && <div className={s.settingHint}>{description}</div>}
      </div>
      <select
        id={id}
        className={s.select}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value} disabled={option.disabled}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  )
}
