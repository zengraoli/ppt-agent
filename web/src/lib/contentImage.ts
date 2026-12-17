import type { Slide, SlideElement } from '@/api/types'

/** Is this image element the page's content picture (content.image)? Old elements without asset_id are matched by the file
 * name in src, which is the asset id (v0.3.2 F7; same rule as tools_deck.is_content_image). */
export function isContentImage(slide: Slide, el: SlideElement): boolean {
  const cid = ((slide.content?.image ?? null) as { asset_id?: string } | null)?.asset_id
  if (!cid || el.type !== 'image' || !el.image) return false
  if (el.image.asset_id) return el.image.asset_id === cid
  return (el.image.src.split('?')[0].split('/').pop() ?? '').split('.')[0] === cid
}
