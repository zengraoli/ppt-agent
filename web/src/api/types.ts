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
  skill?: SkillBrief | null
}

export type GenMode = 'template' | 'html'

/** Showcase (v0.3.2): read-only copies of finished decks; shipped with the product or collected on this machine. */
export interface ShowcaseEntry {
  id: string; title: string; pages: number; gen_mode: GenMode; template_id: string | null; template_builtin: boolean; style_brief: string
  skill: { id: string; name: string } | null; images: { file: string; origin: 'ai' | 'user' | 'web' }[]; created_at: string
  source: 'shipped' | 'local'; note: string; cover?: Slide | null
}

/** Skills (v0.3.2): rule text plus a few settings; the rule text is only shown as plain text, never run. */
export interface SkillUpstream { name: string; url: string; license: string }
export interface SkillConfig {
  gen_mode: GenMode | null; template_id: string | null; page_count: { default: number | null; min: number | null; max: number | null }
  questions: string[]; upstream: SkillUpstream[]; checked_at: string | null; density: 'sparse' | null
}
export interface SkillSummary {
  id: string; name: string; description: string; category: string; category_name: string; scenarios: string
  source: 'builtin' | 'custom'; version: number; gen_mode: GenMode | null; page_count: number | null; updated_at: string | null
}
export interface SkillDetail extends SkillSummary { config: SkillConfig; markdown: string; demos: { id: string; title: string }[] }
export interface SkillList { categories: { id: string; name: string }[]; skills: SkillSummary[] }
export interface SkillBrief { id: string; name: string; version: number; category: string }
export interface SkillFields { name: string; description: string; category: string; scenarios: string; version?: number; markdown: string; config: SkillConfig }
export interface ParsedSkill { skill: SkillFields; problems: string[]; warnings: { line: number; text: string }[]; warning_text: string }
export interface SkillInput {
  name: string; description: string; category: string; scenarios: string; markdown: string; gen_mode: GenMode | null; template_id: string | null
  page_count: number | null; min_pages: number | null; max_pages: number | null; questions: string[]; density: 'sparse' | null
  upstream: SkillUpstream[]; checked_at: string | null
}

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
export type CheckKind = 'cover' | 'toc' | 'section' | 'end'
export interface TemplateCheck {
  version: number; checked_at?: string; model_calls?: number; seconds?: number; error?: string; notes?: string[]; rules_only?: boolean
  pages: Partial<Record<CheckKind, { status: 'ok' | 'fixed' | 'problem'; problems: string[] }>>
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
  check?: TemplateCheck
  created_at?: string
}

export interface FontInfo { id: string; family: string; display_name: string; category: string; weight: number; woff2_url: string }

export interface DeckVersion { id: string; seq: number; author: 'agent' | 'user'; label: string; created_at: string; current: boolean }

export type Annotation = {
  id: string; slide_id: string; slide_index: number; x: number; y: number; text: string
  element?: { id: string; role?: string; type: string; text?: string } | null
}
