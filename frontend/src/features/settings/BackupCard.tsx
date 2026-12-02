import { useState } from 'react'
import { Button } from '../../components/common/Button'
import { Card } from '../../components/common/Form'
import { errorMessage } from '../../components/feedback/feedback'
import { ApiError } from '../../services/api-client'
import { settingsApi } from '../../services/endpoints'
import s from './settings.module.css'

type SaveZipPicker = (options: {
  suggestedName: string
  types: { description: string; accept: Record<string, string[]> }[]
}) => Promise<{ createWritable: () => Promise<WritableStream<Uint8Array>> }>

export function BackupCard() {
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')

  const save = async () => {
    setBusy(true)
    setNotice('')
    setError('')
    const filename = `lifevault-backup-${new Date().toISOString().replace(/[:.]/g, '-')}.zip`
    try {
      const { showSaveFilePicker } = window as Window & { showSaveFilePicker?: SaveZipPicker }
      let destination: Awaited<ReturnType<SaveZipPicker>> | undefined
      if (showSaveFilePicker && window.self === window.top) {
        try {
          destination = await showSaveFilePicker.call(window, {
            suggestedName: filename,
            types: [{ description: 'ZIP archive', accept: { 'application/zip': ['.zip'] } }],
          })
        } catch (caught) {
          if (caught instanceof DOMException && caught.name === 'AbortError') return
          if (!(caught instanceof DOMException && caught.name === 'SecurityError')) throw caught
        }
      }

      const response = await settingsApi.backup()
      if (response.headers.get('Content-Type')?.split(';')[0] !== 'application/zip') {
        throw new Error('The server did not return a ZIP archive.')
      }
      if (destination) {
        if (!response.body) throw new Error('The server did not return a backup file.')
        await response.body.pipeTo(await destination.createWritable())
        setNotice('Backup saved.')
      } else {
        const url = URL.createObjectURL(await response.blob())
        const link = document.createElement('a')
        link.href = url
        link.download = filename
        link.click()
        window.setTimeout(() => URL.revokeObjectURL(url), 1000)
        setNotice('Backup sent to your browser’s downloads.')
      }
    } catch (caught) {
      setError(
        caught instanceof ApiError && caught.status === 404
          ? 'The running backend does not support ZIP backups yet. Restart LifeVault and try again.'
          : `Could not save backup: ${errorMessage(caught)}`,
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className={s.panel}>
      <h2 className={s.panelTitle}>Backup &amp; export</h2>
      <div className={s.stack}>
        <p>Save your vault and uploaded files as an unencrypted ZIP.</p>
        <p>
          To choose a folder if no dialog opens, enable “Ask where to save” in your browser’s
          download settings.
        </p>
        <Button loading={busy} onClick={() => void save()}>
          {busy ? 'Preparing backup…' : 'Save backup ZIP'}
        </Button>
        {notice && <p role="status">{notice}</p>}
        {error && <p role="alert">{error}</p>}
      </div>
    </Card>
  )
}
