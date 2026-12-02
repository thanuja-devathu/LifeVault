/** Splits text into segments, marking those that match any of the given terms. */
export interface Segment {
  text: string
  match: boolean
}

export function highlightSegments(text: string, terms: string[]): Segment[] {
  const cleaned = [
    ...new Set(terms.map((term) => term.trim()).filter((term) => term.length > 0)),
  ].sort((first, second) => second.length - first.length)
  if (cleaned.length === 0 || !text) return [{ text, match: false }]
  const pattern = new RegExp(`(${cleaned.map(escapeRegExp).join('|')})`, 'gi')
  const segments: Segment[] = []
  let last = 0
  for (const match of text.matchAll(pattern)) {
    const index = match.index ?? 0
    if (index > last) segments.push({ text: text.slice(last, index), match: false })
    segments.push({ text: match[0], match: true })
    last = index + match[0].length
  }
  if (last < text.length) segments.push({ text: text.slice(last), match: false })
  return segments
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}
