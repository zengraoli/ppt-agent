export type LayoutName = 'cover' | 'toc' | 'section' | 'bullets' | 'cards' | 'image_text' | 'big_image' | 'statement' | 'end'

export interface Paragraph { text: string; bullet?: boolean }
export interface TextStyle {
  paragraphs: Paragraph[]; font: string; size: number; color: string; bold?: boolean; italic?: boolean
  align: 'left' | 'center' | 'right'; valign: 'top' | 'middle' | 'bottom'; line_height: number
}
export interface ImageSource { page_url?: string; page_title?: string; site_name?: string }
export interface ImageStyle { src: string; fit: 'cover' | 'contain'; radius?: number; source?: ImageSource; asset_id?: string }
export interface ShapeStyle { kind: 'rect' | 'ellipse' | 'line'; fill?: string; stroke?: string; stroke_width?: number; radius?: number; opacity?: number }
export interface SlideElement {
  id: string; type: 'text' | 'image' | 'shape'; x: number; y: number; w: number; h: number
  role?: string; text?: TextStyle; image?: ImageStyle; shape?: ShapeStyle
}
export interface Slide {
  id: string; layout: LayoutName; content: Record<string, unknown>
  background: { image?: string | null; color?: string | null }; elements: SlideElement[]; notes: string; overflow?: boolean
}
export interface Theme {
  palette: { bg: string; primary: string; secondary: string; accent: string; text: string; text_muted: string }
  fonts: { title: string; body: string }
}
export interface Deck { id: string; title: string; template_id: string | null; theme: Theme; slides: Slide[] }

export interface ConversationSummary { id: string; title: string; stage: string; updated_at: string }
export interface UIMessage { id: string; seq: number; role: 'user' | 'assistant' | 'tool'; kind: string; content: any; created_at?: string }
export interface Conversation {
  id: string; title: string; stage: string; deck_id: string | null; template_id: string | null
  image_mode: string | null; outline: Outline | null; messages: UIMessage[]; running?: boolean
}

export interface QuestionOption { label: string; value: string }
export interface Question { id: string; question: string; options: QuestionOption[]; default?: string; allow_custom?: boolean }
export interface OutlineSlide { title: string; points?: string[] }
export interface OutlineSection { title: string; slides: OutlineSlide[] }
export interface Outline {
  title: string; audience?: string; page_count?: number; template_id?: string; image_mode?: string
  sections: OutlineSection[]; has_user_images?: boolean
}

export interface UploadedFile {
  id: string; name: string; size: number; kind: 'document' | 'image'; status: 'parsing' | 'ready' | 'failed'
  role?: string; summary?: string | null; error?: string | null; url?: string | null; asset_id?: string | null
}

export interface TemplateInfo {
  id: string; name: string; source: 'builtin' | 'generated' | 'from_image'; style_brief: string
  palette: Theme['palette']; fonts: Theme['fonts']; previews: { cover?: string | null; section?: string | null; content?: string | null }
  backgrounds?: Record<string, { src: string | null; safe_area: { x: number; y: number; w: number; h: number }; is_dark: boolean }>
  created_at?: string
}

export interface FontInfo { id: string; family: string; display_name: string; category: string; weight: number; woff2_url: string }

export interface DeckVersion { id: string; seq: number; author: 'agent' | 'user'; label: string; created_at: string; current: boolean }

export type Annotation = {
  id: string; slide_id: string; slide_index: number; x: number; y: number; text: string
  element?: { id: string; role?: string; type: string; text?: string } | null
}
