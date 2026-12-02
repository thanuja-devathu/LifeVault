import type { EvalMethodResult, EvalRun, SearchMode } from '../../types/api'

export const METHOD_LABELS: Record<SearchMode, string> = {
  keyword: 'Keyword',
  semantic: 'Semantic',
  hybrid: 'Hybrid',
  hybrid_rerank: 'Hybrid + Reranker',
}

export const METHOD_ORDER: SearchMode[] = ['keyword', 'semantic', 'hybrid', 'hybrid_rerank']

export function sortMethods(methods: EvalMethodResult[]): EvalMethodResult[] {
  return [...methods].sort(
    (left, right) => METHOD_ORDER.indexOf(left.method) - METHOD_ORDER.indexOf(right.method),
  )
}

export function findMethod(run: EvalRun, method: SearchMode): EvalMethodResult | undefined {
  return run.methods.find((evalMethodResult) => evalMethodResult.method === method)
}

/** Hybrid when present, otherwise the first method of the run. */
export function defaultMethod(run: EvalRun): SearchMode | null {
  if (findMethod(run, 'hybrid')) return 'hybrid'
  return sortMethods(run.methods)[0]?.method ?? null
}

export interface ChartRow {
  metric: string
  [method: string]: string | number
}

/** One row per metric, one numeric column per method that exists in the run. */
export function buildChartData(run: EvalRun): ChartRow[] {
  const methods = sortMethods(run.methods)
  const metrics: { label: string; pick: (evalMethodResult: EvalMethodResult) => number }[] = [
    { label: `Precision@${run.k}`, pick: (evalMethodResult) => evalMethodResult.precision_at_k },
    { label: `Recall@${run.k}`, pick: (evalMethodResult) => evalMethodResult.recall_at_k },
    { label: 'MRR', pick: (evalMethodResult) => evalMethodResult.mrr },
  ]
  return metrics.map(({ label, pick }) => {
    const row: ChartRow = { metric: label }
    for (const evalMethodResult of methods) row[evalMethodResult.method] = pick(evalMethodResult)
    return row
  })
}

const fixed2 = (value: number) => value.toFixed(2)

function points(diff: number): string {
  return `${Math.abs(diff * 100).toFixed(1)} percentage points`
}

function compareHigherIsBetter(
  metric: string,
  left: { label: string; value: number },
  right: { label: string; value: number },
): string {
  const diff = left.value - right.value
  if (Math.abs(diff) < 0.005) {
    return `${left.label} and ${right.label} score the same on ${metric} (${fixed2(left.value)}).`
  }
  const [hi, lo] = diff > 0 ? [left, right] : [right, left]
  return `${hi.label} ${metric} is ${points(diff)} higher than ${lo.label} (${fixed2(hi.value)} vs ${fixed2(lo.value)}).`
}

/** Plain-language findings derived only from the measured numbers of a run. */
export function computeTakeaways(run: EvalRun): string[] {
  const methods = sortMethods(run.methods).filter(
    (evalMethodResult) => evalMethodResult.queries_evaluated > 0,
  )
  if (methods.length === 0) return []
  const out: string[] = []
  const cutoff = run.k

  if (methods.length > 1) {
    const best = (pick: (evalMethodResult: EvalMethodResult) => number) =>
      methods.reduce((left, right) => (pick(right) > pick(left) ? right : left))
    const bestMrr = best((evalMethodResult) => evalMethodResult.mrr)
    const tied = methods.filter((method) => Math.abs(method.mrr - bestMrr.mrr) < 0.005)
    if (tied.length === methods.length) {
      out.push(`All methods have the same MRR (${fixed2(bestMrr.mrr)}).`)
    } else {
      out.push(
        `${METHOD_LABELS[bestMrr.method]} has the highest MRR (${fixed2(bestMrr.mrr)}), meaning it ranks the first relevant file highest on average.`,
      )
    }
  }

  const hybrid = findMethod(run, 'hybrid')
  const keyword = findMethod(run, 'keyword')
  if (hybrid && keyword && hybrid.queries_evaluated > 0 && keyword.queries_evaluated > 0) {
    out.push(
      compareHigherIsBetter(
        `Precision@${cutoff}`,
        { label: 'Hybrid', value: hybrid.precision_at_k },
        { label: 'Keyword', value: keyword.precision_at_k },
      ),
    )
    out.push(
      compareHigherIsBetter(
        'MRR',
        { label: 'Hybrid', value: hybrid.mrr },
        { label: 'Keyword', value: keyword.mrr },
      ),
    )
    const diff = hybrid.latency_mean_ms - keyword.latency_mean_ms
    if (Math.abs(diff) < 0.5) {
      out.push(
        `Hybrid and Keyword have about the same average latency (${hybrid.latency_mean_ms.toFixed(1)} ms).`,
      )
    } else {
      const ratio =
        keyword.latency_mean_ms > 0
          ? ` (${(hybrid.latency_mean_ms / keyword.latency_mean_ms).toFixed(1)}×)`
          : ''
      out.push(
        `Hybrid averages ${hybrid.latency_mean_ms.toFixed(1)} ms per query vs ${keyword.latency_mean_ms.toFixed(1)} ms for Keyword — ${Math.abs(diff).toFixed(1)} ms ${diff > 0 ? 'slower' : 'faster'}${ratio}.`,
      )
    }
  }

  const rerank = findMethod(run, 'hybrid_rerank')
  if (rerank && hybrid && rerank.queries_evaluated > 0 && hybrid.queries_evaluated > 0) {
    out.push(
      compareHigherIsBetter(
        `Precision@${cutoff}`,
        { label: 'Hybrid + Reranker', value: rerank.precision_at_k },
        { label: 'Hybrid', value: hybrid.precision_at_k },
      ),
    )
  }

  const unlabeled = Math.max(...run.methods.map((method) => method.queries_without_labels))
  if (unlabeled > 0) {
    out.push(
      `${unlabeled} ${unlabeled === 1 ? 'query has' : 'queries have'} no labelled relevant files and ${unlabeled === 1 ? 'was' : 'were'} excluded from the averages.`,
    )
  }
  if (methods.some((method) => method.queries_evaluated < 20)) {
    out.push(
      'Small evaluation sets give noisy results; add more labelled queries before drawing conclusions.',
    )
  }
  return out
}
