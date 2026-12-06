import { useDeck } from '@/store/deck'
import { SlideView } from '@/deck/SlideView'
import { usePanel } from '@/deck/panel'

export function DeckCard({ title, pages, deck_id }: { title: string; pages: number; deck_id: string; version_seq?: number }) {
  const deck = useDeck((s) => (s.deckId === deck_id ? s.deck : null))
  const versionSeq = useDeck((s) => s.versionSeq)
  const first = deck?.slides[0]
  return (
    <button onClick={() => usePanel.setState({ open: true })}
      className="flex w-full items-center gap-4 rounded-xl border border-line bg-chalk p-3 text-left hover:border-mist cursor-pointer">
      <div className="h-[63px] w-28 shrink-0 overflow-hidden rounded border border-line bg-paper">
        {first && <SlideView slide={first} width={112} />}
      </div>
      <div className="min-w-0">
        <div className="truncate text-sm font-medium">{deck?.title || title}</div>
        <div className="mt-0.5 text-xs text-graphite">{deck?.slides.length ?? pages} 页{deck ? `，版本 ${versionSeq}` : ''}</div>
      </div>
    </button>
  )
}
