import { useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Card } from '../../components/common/Form'
import type { EvalRun, SearchMode } from '../../types/api'
import { formatDateTime, formatMs } from '../../utils/format'
import s from './analytics.module.css'
import {
  METHOD_LABELS,
  buildChartData,
  computeTakeaways,
  defaultMethod,
  findMethod,
  sortMethods,
} from './evaluation-logic'

const METHOD_COLORS: Record<SearchMode, string> = {
  keyword: 'var(--color-docx)',
  semantic: 'var(--color-image)',
  hybrid: 'var(--color-accent)',
  hybrid_rerank: 'var(--color-success)',
}

const score = (value: number) => value.toFixed(2)

export function ResultsPanel({ run }: { run: EvalRun }) {
  const [picked, setPicked] = useState<SearchMode | null>(null)
  const methods = sortMethods(run.methods)
  const method = picked && findMethod(run, picked) ? picked : defaultMethod(run)
  const current = method ? findMethod(run, method) : undefined
  const chartData = buildChartData(run)
  const takeaways = computeTakeaways(run)
  const runConfig = run.config

  return (
    <div className={s.stack} aria-label="Evaluation results">
      <Card>
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            gap: 12,
            flexWrap: 'wrap',
            marginBottom: 16,
          }}
        >
          <h2 className={s.sectionTitle} style={{ margin: 0 }}>
            Results — {run.dataset_name}
          </h2>
          <div className={s.segmented} role="group" aria-label="Method shown in the KPI cards">
            {methods.map((evalMethodResult) => (
              <button
                key={evalMethodResult.method}
                type="button"
                className={s.segment}
                aria-pressed={evalMethodResult.method === method}
                onClick={() => setPicked(evalMethodResult.method)}
              >
                {METHOD_LABELS[evalMethodResult.method]}
              </button>
            ))}
          </div>
        </div>
        {current && (
          <div className={s.kpis}>
            <div className={s.kpi}>
              <span className={s.kpiLabel}>Precision@{run.k}</span>
              <span className={s.kpiValue} data-testid="kpi-precision">
                {score(current.precision_at_k)}
              </span>
            </div>
            <div className={s.kpi}>
              <span className={s.kpiLabel}>Recall@{run.k}</span>
              <span className={s.kpiValue} data-testid="kpi-recall">
                {score(current.recall_at_k)}
              </span>
            </div>
            <div className={s.kpi}>
              <span className={s.kpiLabel}>MRR</span>
              <span className={s.kpiValue} data-testid="kpi-mrr">
                {score(current.mrr)}
              </span>
            </div>
            <div className={s.kpi}>
              <span className={s.kpiLabel}>Avg. latency</span>
              <span className={s.kpiValue} data-testid="kpi-latency">
                {formatMs(current.latency_mean_ms)}
              </span>
            </div>
          </div>
        )}
      </Card>

      <div className={s.twoCol}>
        <Card>
          <h2 className={s.sectionTitle}>Method comparison</h2>
          <div
            className={s.chartBox}
            role="img"
            aria-label={`Grouped bar chart comparing ${methods.map((evalMethodResult) => METHOD_LABELS[evalMethodResult.method]).join(', ')} on Precision@${run.k}, Recall@${run.k} and MRR`}
          >
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 8, right: 8, bottom: 8, left: 0 }}>
                <CartesianGrid
                  strokeDasharray="3 3"
                  stroke="var(--color-border)"
                  vertical={false}
                />
                <XAxis dataKey="metric" stroke="var(--color-text-muted)" />
                <YAxis domain={[0, 1]} stroke="var(--color-text-muted)" />
                <Tooltip
                  shared
                  cursor={{ fill: 'var(--color-accent-soft)' }}
                  contentStyle={{
                    backgroundColor: 'var(--color-surface)',
                    border: '1px solid var(--color-border-strong)',
                    borderRadius: 'var(--radius-sm)',
                    boxShadow: 'var(--shadow-md)',
                  }}
                  labelStyle={{ color: 'var(--color-text)', fontWeight: 600 }}
                  itemStyle={{ color: 'var(--color-text)' }}
                  formatter={(value) =>
                    typeof value === 'number' ? value.toFixed(3) : String(value)
                  }
                />
                <Legend />
                {methods.map((evalMethodResult) => (
                  <Bar
                    key={evalMethodResult.method}
                    dataKey={evalMethodResult.method}
                    name={METHOD_LABELS[evalMethodResult.method]}
                    fill={METHOD_COLORS[evalMethodResult.method]}
                    radius={[4, 4, 0, 0]}
                    isAnimationActive={false}
                  />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card>
          <h2 className={s.sectionTitle}>Key takeaways</h2>
          {takeaways.length > 0 ? (
            <ul className={s.takeaways}>
              {takeaways.map((takeaway) => (
                <li key={takeaway}>
                  <span className={s.check} aria-hidden="true">
                    ✓
                  </span>
                  <span>{takeaway}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className={s.explain}>No labelled queries were evaluated in this run.</p>
          )}
        </Card>
      </div>

      <Card>
        <h2 className={s.sectionTitle}>Metrics by method</h2>
        <div className={s.tableWrap}>
          <table className={s.table}>
            <thead>
              <tr>
                <th scope="col">Method</th>
                <th scope="col">Precision@{run.k}</th>
                <th scope="col">Recall@{run.k}</th>
                <th scope="col">MRR</th>
                <th scope="col">NDCG@{run.k}</th>
                <th scope="col">Latency mean</th>
                <th scope="col">Latency median</th>
                <th scope="col">Latency p95</th>
                <th scope="col">Queries evaluated</th>
                <th scope="col">Without labels</th>
              </tr>
            </thead>
            <tbody>
              {methods.map((evalMethodResult) => (
                <tr key={evalMethodResult.method}>
                  <th scope="row">{METHOD_LABELS[evalMethodResult.method]}</th>
                  <td>{score(evalMethodResult.precision_at_k)}</td>
                  <td>{score(evalMethodResult.recall_at_k)}</td>
                  <td>{score(evalMethodResult.mrr)}</td>
                  <td>{score(evalMethodResult.ndcg_at_k)}</td>
                  <td>{formatMs(evalMethodResult.latency_mean_ms)}</td>
                  <td>{formatMs(evalMethodResult.latency_median_ms)}</td>
                  <td>{formatMs(evalMethodResult.latency_p95_ms)}</td>
                  <td>{evalMethodResult.queries_evaluated}</td>
                  <td>{evalMethodResult.queries_without_labels}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <h2 className={s.sectionTitle}>Run details</h2>
        <dl className={s.meta}>
          <div>
            <dt>Evaluated</dt>
            <dd>{formatDateTime(run.created_at)}</dd>
          </div>
          <div>
            <dt>Dataset</dt>
            <dd>{run.dataset_name}</dd>
          </div>
          <div>
            <dt>Queries</dt>
            <dd>{run.query_count}</dd>
          </div>
          <div>
            <dt>K</dt>
            <dd>{run.k}</dd>
          </div>
          <div>
            <dt>Duration</dt>
            <dd>{formatMs(run.duration_ms)}</dd>
          </div>
          <div>
            <dt>Embedding model</dt>
            <dd>{runConfig.embedding_model_id}</dd>
          </div>
          <div>
            <dt>Reranker model</dt>
            <dd>{runConfig.reranker_model_id ?? 'Not used'}</dd>
          </div>
          <div>
            <dt>Chunk size / overlap</dt>
            <dd>
              {runConfig.chunk_target_tokens} / {runConfig.chunk_overlap_tokens} tokens
            </dd>
          </div>
          <div>
            <dt>RRF k</dt>
            <dd>{runConfig.rrf_k}</dd>
          </div>
          <div>
            <dt>Top-K (keyword / semantic / rerank)</dt>
            <dd>
              {runConfig.keyword_top_k} / {runConfig.semantic_top_k} / {runConfig.rerank_top_k}
            </dd>
          </div>
          <div>
            <dt>Index version</dt>
            <dd>{runConfig.index_version ?? '—'}</dd>
          </div>
          <div>
            <dt>Corpus documents</dt>
            <dd>{runConfig.corpus_documents}</dd>
          </div>
          <div>
            <dt>Machine</dt>
            <dd>{runConfig.machine}</dd>
          </div>
        </dl>
      </Card>
    </div>
  )
}
