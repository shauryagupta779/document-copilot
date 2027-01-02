import { CitationMarker } from '@/components/chat/CitationMarker'
import type { SourceCitation } from '@/components/chat/SourcePassageDialog'

type AssistantAnswerProps = {
  answer: string
  citations: SourceCitation[]
  selectedCitationIndex: number | null
  onSelectCitation: (citation: SourceCitation) => void
}

export function AssistantAnswer({
  answer,
  citations,
  selectedCitationIndex,
  onSelectCitation,
}: AssistantAnswerProps) {
  const citationsByIndex = new Map(citations.map((citation) => [citation.citation_index, citation]))
  const segments = answer.split(/(\[\d+\])/g)

  return (
    <p className="whitespace-pre-wrap text-sm leading-6 text-foreground/90">
      {segments.map((segment, index) => {
        const match = /^\[(\d+)\]$/.exec(segment)
        const citation = match ? citationsByIndex.get(Number(match[1])) : undefined
        if (!citation) return <span key={`text-${index}`}>{segment}</span>
        return (
          <CitationMarker
            key={`citation-${index}`}
            index={citation.citation_index}
            selected={selectedCitationIndex === citation.citation_index}
            onSelect={() => onSelectCitation(citation)}
          />
        )
      })}
    </p>
  )
}
