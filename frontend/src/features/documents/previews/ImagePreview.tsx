import { TextBlocks } from './TextBlocks'
import type { TextBlocksProps } from './TextBlocks'
import v from '../viewer.module.css'

interface ImagePreviewProps extends TextBlocksProps {
  src: string
  filename: string
}

export function ImagePreview({ src, filename, ...text }: ImagePreviewProps) {
  return (
    <div className={v.image}>
      <img src={src} alt={filename} className={v.imageEl} />
      <section aria-label="Searchable image content">
        <h3 className={v.sectionTitle}>Searchable image content</h3>
        {text.blocks.length === 0 ? (
          <p className="muted">No OCR text or visual description has been indexed.</p>
        ) : (
          <TextBlocks {...text} />
        )}
      </section>
    </div>
  )
}
