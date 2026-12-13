import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '@/api/client'
import type { Deck } from '@/api/types'
import { SLIDE_H, SLIDE_W, SlideView } from '@/deck/SlideView'

/** Fullscreen presentation: arrow keys / space / click to navigate, Esc to exit. */
export default function Present() {
  const { deckId } = useParams<{ deckId: string }>()
  const [deck, setDeck] = useState<Deck | null>(null)
  const [i, setI] = useState(0)
  const [size, setSize] = useState({ w: window.innerWidth, h: window.innerHeight })
  const root = useRef<HTMLDivElement>(null)

  useEffect(() => { if (deckId) api.getDeck(deckId).then(setDeck) }, [deckId])
  useEffect(() => {
    const onResize = () => setSize({ w: window.innerWidth, h: window.innerHeight })
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])
  useEffect(() => {
    if (!deck) return
    const n = deck.slides.length
    const onKey = (e: KeyboardEvent) => {
      if (['ArrowRight', 'ArrowDown', 'PageDown', ' ', 'Enter'].includes(e.key)) { e.preventDefault(); setI((x) => Math.min(n - 1, x + 1)) }
      if (['ArrowLeft', 'ArrowUp', 'PageUp', 'Backspace'].includes(e.key)) { e.preventDefault(); setI((x) => Math.max(0, x - 1)) }
      if (e.key === 'Home') setI(0)
      if (e.key === 'End') setI(n - 1)
      if (e.key === 'Escape' && !document.fullscreenElement) window.close()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [deck])

  if (!deck) return <div className="flex h-full items-center justify-center bg-black text-white/60">加载中…</div>
  const width = Math.min(size.w, (size.h * SLIDE_W) / SLIDE_H)
  return (
    <div ref={root} className="flex h-full select-none items-center justify-center bg-black" onClick={() => setI((x) => Math.min(deck.slides.length - 1, x + 1))}
      onContextMenu={(e) => { e.preventDefault(); setI((x) => Math.max(0, x - 1)) }}>
      <SlideView slide={deck.slides[i]} width={width} />
      <div className="fixed bottom-3 right-4 flex items-center gap-3 text-xs text-white/50">
        <span>{i + 1} / {deck.slides.length}</span>
        {!document.fullscreenElement && (
          <button className="rounded border border-white/30 px-2 py-0.5 hover:text-white cursor-pointer"
            onClick={(e) => { e.stopPropagation(); root.current?.requestFullscreen() }}>全屏</button>
        )}
      </div>
    </div>
  )
}
