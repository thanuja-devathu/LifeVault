export type AnswerSegment =
  { kind: 'text'; text: string } | { kind: 'citations'; key: number; ids: string[] }

const MARKER = /\[((?:S\d+)(?:\s*,\s*S\d+)*)\]/g

/** Splits generated answer text into plain text and `[S1, S2]` citation markers. */
export function splitAnswer(text: string): AnswerSegment[] {
  const segments: AnswerSegment[] = []
  let last = 0
  for (const match of text.matchAll(MARKER)) {
    const index = match.index ?? 0
    if (index > last) segments.push({ kind: 'text', text: text.slice(last, index) })
    const ids = (match[1] ?? '').split(',').map((id) => id.trim())
    segments.push({ kind: 'citations', key: index, ids })
    last = index + match[0].length
  }
  if (last < text.length) segments.push({ kind: 'text', text: text.slice(last) })
  return segments
}
