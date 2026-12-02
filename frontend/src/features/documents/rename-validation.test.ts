import { describe, expect, it } from 'vitest'
import { MAX_DISPLAY_NAME_LENGTH, validateDisplayName } from './rename-validation'

describe('validateDisplayName', () => {
  it('accepts a new name with the same extension', () => {
    expect(validateDisplayName('report.pdf', 'Annual report.pdf')).toBeNull()
    expect(validateDisplayName('report.pdf', '  Annual.PDF  ')).toBeNull()
  })

  it('rejects empty, overlong and path-like names', () => {
    expect(validateDisplayName('a.pdf', '   ')).toMatch(/enter a file name/i)
    expect(validateDisplayName('a.pdf', `${'x'.repeat(MAX_DISPLAY_NAME_LENGTH)}.pdf`)).toMatch(
      /at most 255/i,
    )
    expect(validateDisplayName('a.pdf', 'dir/b.pdf')).toMatch(/cannot contain/i)
    expect(validateDisplayName('a.pdf', 'dir\\b.pdf')).toMatch(/cannot contain/i)
  })

  it('requires the extension to stay the same', () => {
    expect(validateDisplayName('a.pdf', 'a.txt')).toBe('Keep the .pdf extension.')
    expect(validateDisplayName('a.pdf', 'a')).toBe('Keep the .pdf extension.')
    expect(validateDisplayName('notes', 'notes.txt')).toMatch(/no extension/i)
  })
})
