import { create } from 'zustand'

/** Layout state of the right-hand PPT panel. */
export const usePanel = create<{ open: boolean; width: number }>(() => ({ open: true, width: 0 }))
