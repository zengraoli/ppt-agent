export type LayoutName = 'cover' | 'toc' | 'section' | 'bullets' | 'cards' | 'image_text' | 'big_image' | 'statement' | 'end'
  | 'flow' | 'timeline' | 'table' | 'compare' | 'phases' | 'icon_cards' | 'stats'

export interface Run { text: string; bold?: boolean; color?: string }
/** paragraph fields override the box's TextStyle; runs carry local bold / colour (v0.3.1 task doc 4.1) */
export interface Paragraph {
  text: string; bullet?: boolean; runs?: Run[]
  size?: number; color?: string; bold?: boolean; font?: string; line_height?: number; space_before?: number
}
export interface TextStyle {
  paragraphs: Paragraph[]; font: string; size: number; color: string; bold?: boolean; italic?: boolean
  align: 'left' | 'center' | 'right'; valign: 'top' | 'middle' | 'bottom'; line_height: number
}
export interface ImageSource { page_url?: string; page_title?: string; site_name?: string }
export interface ImageStyle { src: string; fit: 'cover' | 'contain'; radius?: number; source?: ImageSource; asset_id?: string }
export interface ShapeStyle { kind: 'rect' | 'ellipse' | 'line'; fill?: string | null; stroke?: string; stroke_width?: number; radius?: number; opacity?: number; arrow?: 'end' }
export interface IconStyle { name: string; color: string }
export interface SlideElement {
  id: string; type: 'text' | 'image' | 'shape' | 'icon'; x: number; y: number; w: number; h: number
  role?: string; text?: TextStyle; image?: ImageStyle; shape?: ShapeStyle; icon?: IconStyle
  /** template decor: not selectable, draggable or deletable in the editor */
  locked?: boolean
}
export interface Slide {
  id: string; layout: LayoutName; content: Record<string, unknown>
  background: { image?: string | null; color?: string | null }; elements: SlideElement[]; notes: string; overflow?: boolean
  /** present = this page was designed by the model (HTML mode); body is the design area in canvas px */
  free?: { body: { x: number; y: number; w: number; h: number } }
}
export interface Theme {
  palette: { bg: string; primary: string; secondary: string; accent: string; text: string; text_muted: string }
  fonts: { title: string; body: string }
}
export interface Deck {
  id: string; title: string; template_id: string | null; theme: Theme; slides: Slide[]
  gen_mode?: 'template' | 'html'
  style?: { brief: string; card?: { fill: string; stroke?: string | null; radius: number } }
}

export interface ConversationSummary { id: string; title: string; stage: string; updated_at: string }
export interface UIMessage { id: string; seq: number; role: 'user' | 'assistant' | 'tool'; kind: string; content: any; created_at?: string }
export interface Conversation {
  id: string; title: string; stage: string; deck_id: string | null; template_id: string | null
  image_mode: string | null; outline: Outline | null; messages: UIMessage[]; running?: boolean
  gen_mode?: GenMode | null
}

export type GenMode = 'template' | 'html'

export interface QuestionOption { label: string; value: string }
export interface Question { id: string; question: string; options: QuestionOption[]; default?: string; allow_custom?: boolean }
export interface OutlineSlide { title: string; layout?: LayoutName; points?: string[]; visual?: string; visual_kind?: 'photo' | 'figure' | 'illustration' }
export type PictureSource = 'user' | 'web' | 'ai'  // where a deck's pictures may come from (round 7)
export interface OutlineSource { title: string; url?: string; site_name?: string }
export interface OutlineSection { title: string; slides: OutlineSlide[] }
export interface Outline {
  title: string; audience?: string; goal?: string; storyline?: string; page_count?: number; template_id?: string
  image_mode?: string  // before round 7; image_sources replaces it
  image_sources?: PictureSource[]
  sources?: OutlineSource[]; sections: OutlineSection[]; has_user_images?: boolean
  gen_mode?: GenMode; style_brief?: string
}

export interface UploadedFile {
  id: string; name: string; size: number; kind: 'document' | 'image'; status: 'parsing' | 'ready' | 'failed'
  role?: string; summary?: string | null; error?: string | null; url?: string | null; asset_id?: string | null
}

export interface Box { x: number; y: number; w: number; h: number }
export interface TemplateSlot extends Box { align?: 'left' | 'center' | 'right'; color?: string; box?: { fill?: string | null; stroke?: string | null; stroke_width?: number | null; radius?: number; pad_x?: number; hug?: boolean } }
export interface ImportReport {
  pages: Partial<Record<'cover' | 'toc' | 'section' | 'content' | 'end', number>>; font_map: Record<string, string>
  kept: { page: number; id: number; kind: string; as: string }[]; dropped: { page: number; id: number; kind: string; reason: string }[]
  renderer: 'com' | 'structural'; notes: string[]; by?: string; reused?: boolean; thumbs?: Record<string, string>; seconds?: number; slide_count?: number
}
export interface TemplateInfo {
  id: string; name: string; source: 'builtin' | 'generated' | 'from_image' | 'imported'; style_brief: string
  palette: Theme['palette']; fonts: Theme['fonts']
  previews: { cover?: string | null; toc?: string | null; section?: string | null; content?: string | null; end?: string | null }
  backgrounds?: Record<string, { src: string | null; color?: string; safe_area: Box; is_dark: boolean }>
  version?: number
  decor?: Record<string, Omit<SlideElement, 'id'>[]>
  slots?: Record<string, { title?: TemplateSlot; page_number?: TemplateSlot; body?: Box }>
  components?: { card?: { fill?: string; stroke?: string; stroke_width?: number; radius?: number }; band?: { fill?: string; text?: string }
    callout?: { fill?: string; radius?: number }; accents?: string[] }
  font_map?: Record<string, string>; origin_file?: string; import_report?: ImportReport
  created_at?: string
}

export interface FontInfo { id: string; family: string; display_name: string; category: string; weight: number; woff2_url: string }

export interface DeckVersion { id: string; seq: number; author: 'agent' | 'user'; label: string; created_at: string; current: boolean }

export type Annotation = {
  id: string; slide_id: string; slide_index: number; x: number; y: number; text: string
  element?: { id: string; role?: string; type: string; text?: string } | null
}
