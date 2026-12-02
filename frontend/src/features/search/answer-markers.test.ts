import { describe, expect, it } from 'vitest'
import { splitAnswer } from './answer-markers'

describe('splitAnswer', () => {
  it('returns plain text untouched', () => {
    expect(splitAnswer('No markers here')).toEqual([{ kind: 'text', text: 'No markers here' }])
    expect(splitAnswer('')).toEqual([])
  })

  it('separates single and grouped citation markers from the text around them', () => {
    expect(splitAnswer('Score is 7 [S1] and 6.5 [S2, S3].')).toEqual([
      { kind: 'text', text: 'Score is 7 ' },
      { kind: 'citations', key: 11, ids: ['S1'] },
      { kind: 'text', text: ' and 6.5 ' },
      { kind: 'citations', key: 24, ids: ['S2', 'S3'] },
      { kind: 'text', text: '.' },
    ])
  })

  it('ignores brackets that are not citation ids', () => {
    expect(splitAnswer('See [note] and [S]')).toEqual([
      { kind: 'text', text: 'See [note] and [S]' },
    ])
  })
})
