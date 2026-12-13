import type { LayoutName } from '@/api/types'

/** Chinese names of the layouts (shared by the outline card and the "new page" menu). Keep in sync with backend LAYOUT_NAMES_ZH. */
export const LAYOUT_ZH: Record<LayoutName, string> = {
  cover: '封面', toc: '目录', section: '章节页', bullets: '要点', cards: '卡片', image_text: '图文', big_image: '大图',
  statement: '结论', end: '结束页', flow: '流程', timeline: '时间线', table: '表格', compare: '左右对比', phases: '分阶段',
  icon_cards: '图标卡片', stats: '数字指标',
}

/** Layouts whose content are points / items (the variety and density rules apply to them). */
export const CONTENT_LAYOUTS: LayoutName[] = ['bullets', 'cards', 'image_text', 'flow', 'timeline', 'table', 'compare', 'phases', 'icon_cards', 'stats']
/** Layouts whose outline entry has no points (cover, toc, section, end). */
export const FRAME_LAYOUTS: LayoutName[] = ['cover', 'toc', 'section', 'end']
/** Pickable in the outline card dropdown. */
export const OUTLINE_LAYOUTS: LayoutName[] = [...CONTENT_LAYOUTS, 'big_image', 'statement']
