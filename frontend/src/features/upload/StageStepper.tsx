import { STAGES, STAGE_LABELS } from './upload-types'
import type { UploadEntry } from './upload-types'
import s from './upload.module.css'

/** Server-reported indexing stage as a stepper, with job progress when available. */
export function StageStepper({ entry }: { entry: UploadEntry }) {
  const stage = entry.stage ?? 'queued'
  const current = STAGES.indexOf(stage)
  const percent = entry.progress === null ? null : Math.round(entry.progress * 100)
  return (
    <div className={s.stageWrap}>
      <div className={s.stageLabel} aria-live="polite">
        <span className={s.stageName}>{STAGE_LABELS[stage]}</span>
        {percent !== null && <span> · {percent}%</span>}
      </div>
      <ol className={s.stepper} aria-label="Indexing stages">
        {STAGES.map((st, i) => (
          <li
            key={st}
            title={STAGE_LABELS[st]}
            className={`${s.dot} ${i < current ? s.dotDone : ''} ${i === current ? s.dotCurrent : ''}`}
            aria-current={i === current ? 'step' : undefined}
          />
        ))}
      </ol>
      {percent !== null && (
        <div
          className={s.bar}
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          aria-label={`${entry.file.name} indexing progress`}
        >
          <div className={s.barFill} style={{ width: `${percent}%` }} />
        </div>
      )}
    </div>
  )
}
