import { EmptyState } from '../../../components/feedback/feedback'
import { TextBlocks } from './TextBlocks'
import type { TextBlocksProps } from './TextBlocks'

export function TextPreview(props: TextBlocksProps) {
  if (props.blocks.length === 0) {
    return (
      <EmptyState title="No extracted text">
        No readable text was extracted from this file.
      </EmptyState>
    )
  }
  return <TextBlocks {...props} />
}
