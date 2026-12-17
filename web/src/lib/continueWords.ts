/** Typing "继续" counts as approving the outline (v0.3.2 15.2 item 4): only these short phrases, after trimming whitespace
 * and trailing punctuation; English is case-insensitive. Anything else ("继续，但把第 3 页删掉") is a request for the agent. */
const WORDS = new Set(['继续', '继续生成', '继续吧', '开始', '开始生成', '开始吧', '确认', '确认生成', '确认并生成', '生成', '生成吧', 'continue'])

export function isContinueWord(text: string): boolean {
  return WORDS.has(text.trim().replace(/[。．.！!～~，,]+$/, '').trim().toLowerCase())
}
