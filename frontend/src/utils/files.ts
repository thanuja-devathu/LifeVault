export const ACCEPTED_EXTENSIONS = [
  'pdf',
  'png',
  'jpg',
  'jpeg',
  'docx',
  'txt',
  'csv',
  'xlsx',
] as const

export function extensionOf(filename: string): string {
  const i = filename.lastIndexOf('.')
  return i >= 0 ? filename.slice(i + 1).toLowerCase() : ''
}

export interface FileCheck {
  ok: boolean
  reason: string | null
}

export function validateFile(file: { name: string; size: number }, maxMb: number): FileCheck {
  const ext = extensionOf(file.name)
  if (!(ACCEPTED_EXTENSIONS as readonly string[]).includes(ext)) {
    return { ok: false, reason: `.${ext || '?'} files are not supported` }
  }
  if (file.size === 0) return { ok: false, reason: 'File is empty' }
  if (file.size > maxMb * 1024 * 1024) {
    return { ok: false, reason: `Larger than the ${maxMb} MB limit` }
  }
  return { ok: true, reason: null }
}
