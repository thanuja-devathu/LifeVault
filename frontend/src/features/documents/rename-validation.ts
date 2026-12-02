import { extensionOf } from '../../utils/files'

export const MAX_DISPLAY_NAME_LENGTH = 255

/** Mirrors the backend rules so obvious mistakes are caught before a request is sent. */
export function validateDisplayName(currentName: string, nextName: string): string | null {
  const name = nextName.trim()
  if (name === '') return 'Enter a file name.'
  if (name.length > MAX_DISPLAY_NAME_LENGTH) {
    return `Use at most ${MAX_DISPLAY_NAME_LENGTH} characters.`
  }
  if (/[\\/]/.test(name)) return 'The name cannot contain / or \\.'
  const extension = extensionOf(currentName)
  if (extensionOf(name) !== extension) {
    return extension
      ? `Keep the .${extension} extension.`
      : 'This file has no extension, so the new name cannot have one.'
  }
  return null
}
