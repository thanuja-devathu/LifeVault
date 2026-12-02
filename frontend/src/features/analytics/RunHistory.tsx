import { Card } from '../../components/common/Form'
import type { EvalRun } from '../../types/api'
import { formatDate } from '../../utils/format'
import s from './analytics.module.css'
import { findMethod } from './evaluation-logic'

interface RunHistoryProps {
  runs: EvalRun[]
  selectedId: string | undefined
  onSelect: (id: string) => void
}

export function RunHistory({ runs, selectedId, onSelect }: RunHistoryProps) {
  return (
    <Card>
      <h2 className={s.sectionTitle}>Run history</h2>
      <p className={s.explain} style={{ marginBottom: 12 }}>
        Select a run to inspect it. Hybrid scores are shown for a quick comparison between runs.
      </p>
      <div className={s.tableWrap}>
        <table className={s.table}>
          <thead>
            <tr>
              <th scope="col">Date</th>
              <th scope="col">Dataset</th>
              <th scope="col">K</th>
              <th scope="col">Queries</th>
              <th scope="col">Hybrid P@K</th>
              <th scope="col">Hybrid MRR</th>
              <th scope="col">
                <span className="sr-only">Action</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {runs.map((run) => {
              const hybrid = findMethod(run, 'hybrid')
              const isSelected = run.id === selectedId
              return (
                <tr key={run.id} aria-selected={isSelected}>
                  <td>{formatDate(run.created_at)}</td>
                  <td>{run.dataset_name}</td>
                  <td>{run.k}</td>
                  <td>{run.query_count}</td>
                  <td>{hybrid ? hybrid.precision_at_k.toFixed(2) : '—'}</td>
                  <td>{hybrid ? hybrid.mrr.toFixed(2) : '—'}</td>
                  <td>
                    {isSelected ? (
                      <span className={s.rowStatus} aria-current="true">
                        Viewing
                      </span>
                    ) : (
                      <button
                        type="button"
                        className={s.rowBtn}
                        aria-label={`View run of ${run.dataset_name} from ${formatDate(run.created_at)}`}
                        onClick={() => onSelect(run.id)}
                      >
                        View
                      </button>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </Card>
  )
}
