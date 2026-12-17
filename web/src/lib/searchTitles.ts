/** Conversation search by title (v0.3.2 16.2): every whitespace-separated word must appear, case-insensitive; the order of
 * the input is kept (most recent first). */
export function searchWords(query: string): string[] {
  return query.toLowerCase().split(/\s+/).filter(Boolean)
}

export function filterByTitle<T extends { title: string }>(items: T[], query: string): T[] {
  const words = searchWords(query)
  if (!words.length) return items
  return items.filter((it) => { const t = it.title.toLowerCase(); return words.every((w) => t.includes(w)) })
}

/** The title split into plain and matched parts, for highlighting without innerHTML. */
export function highlightParts(title: string, query: string): { text: string; hit: boolean }[] {
  const words = searchWords(query)
  if (!words.length) return [{ text: title, hit: false }]
  const lower = title.toLowerCase()
  const hit = new Array<boolean>(title.length).fill(false)
  for (const w of words) {
    for (let i = lower.indexOf(w); i >= 0; i = lower.indexOf(w, i + 1)) hit.fill(true, i, i + w.length)
  }
  const parts: { text: string; hit: boolean }[] = []
  for (let i = 0; i < title.length; i++) {
    const last = parts[parts.length - 1]
    if (last && last.hit === hit[i]) last.text += title[i]
    else parts.push({ text: title[i], hit: hit[i] })
  }
  return parts
}
