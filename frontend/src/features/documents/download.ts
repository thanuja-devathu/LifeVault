import { fileUrl } from '../../services/api-client'

/** Triggers a browser download without navigating away from the SPA. */
export function startDownload(documentId: string): void {
  const link = document.createElement('a')
  link.href = fileUrl(documentId, 'download')
  link.rel = 'noopener'
  document.body.appendChild(link)
  link.click()
  link.remove()
}
