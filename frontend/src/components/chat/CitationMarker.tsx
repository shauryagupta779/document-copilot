type CitationMarkerProps = {
  index: number
  selected: boolean
  onSelect: () => void
}

export function CitationMarker({ index, selected, onSelect }: CitationMarkerProps) {
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-label={`Open source passage ${index}`}
      title={`Open cited source ${index}`}
      className={`mx-0.5 inline-flex size-5 translate-y-[-1px] items-center justify-center rounded align-baseline text-[11px] font-semibold tabular-nums transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring ${
        selected
          ? 'bg-primary text-primary-foreground'
          : 'bg-muted text-muted-foreground hover:bg-foreground hover:text-background'
      }`}
    >
      {index}
    </button>
  )
}
