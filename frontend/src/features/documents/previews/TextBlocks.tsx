import { useEffect, useRef } from 'react'
import { Highlighted } from '../../../components/common/Highlighted'
import type { ContentBlock } from '../../../types/api'
import v from '../viewer.module.css'

interface BlockViewProps {
  block: ContentBlock
  showHeading: boolean
  highlighted: boolean
  terms: string[]
  index: number
}

function BlockView({ block, showHeading, highlighted, terms, index }: BlockViewProps) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (highlighted) ref.current?.scrollIntoView?.({ block: 'center', behavior: 'smooth' })
  }, [highlighted])

  const headingOnly = block.heading !== null && block.text.trim() === block.heading.trim()
  return (
    <div
      ref={ref}
      id={`block-${index}`}
      className={`${v.block} ${highlighted ? v.blockActive : ''}`}
      data-highlighted={highlighted ? 'true' : undefined}
      aria-current={highlighted ? 'location' : undefined}
    >
      {block.heading && showHeading && (
        <h3 className={v.blockHeading}>
          <Highlighted text={block.heading} terms={terms} />
        </h3>
      )}
      {!headingOnly && (
        <p className={v.blockText}>
          <Highlighted text={block.text} terms={terms} />
        </p>
      )}
      <span className={v.blockLabel}>{block.locator.label}</span>
    </div>
  )
}

export interface TextBlocksProps {
  blocks: ContentBlock[]
  targetIndex: number
  terms: string[]
}

/** Extracted text blocks with search-term highlighting; scrolls to the target block. */
export function TextBlocks({ blocks, targetIndex, terms }: TextBlocksProps) {
  return (
    <div className={v.blocks}>
      {blocks.map((block, i) => (
        <BlockView
          key={i}
          index={i}
          block={block}
          terms={terms}
          highlighted={i === targetIndex}
          showHeading={i === 0 || blocks[i - 1]?.heading !== block.heading}
        />
      ))}
    </div>
  )
}
