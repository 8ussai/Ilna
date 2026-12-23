import type { Stroke } from './drawing'

// undo steps kept; older ones are dropped
export const HISTORY_LIMIT = 200

// each page's strokes, with the earlier and undone versions of all of them (adding or deleting a page is undoable too)
export type PageHistory = { pages: Stroke[][]; past: Stroke[][][]; future: Stroke[][][] }

export type HistoryAction = { type: 'change'; pages: Stroke[][] } | { type: 'undo' } | { type: 'redo' }

// a history that starts at these pages
export function startHistory(pages: Stroke[][]): PageHistory {
  return { pages, past: [], future: [] }
}

// a change keeps the old pages for undo and drops anything undone; undo and redo step through them
export function pageHistory(state: PageHistory, action: HistoryAction): PageHistory {
  switch (action.type) {
    case 'change':
      return { pages: action.pages, past: [...state.past.slice(-(HISTORY_LIMIT - 1)), state.pages], future: [] }
    case 'undo':
      if (state.past.length === 0) return state
      return { pages: state.past[state.past.length - 1], past: state.past.slice(0, -1), future: [state.pages, ...state.future] }
    case 'redo':
      if (state.future.length === 0) return state
      return { pages: state.future[0], past: [...state.past, state.pages], future: state.future.slice(1) }
  }
}
