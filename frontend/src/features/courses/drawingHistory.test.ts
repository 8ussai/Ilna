// Undo and redo in the drawing editor.
import { describe, expect, it } from 'vitest'
import type { Stroke } from './drawing'
import { HISTORY_LIMIT, pageHistory, startHistory } from './drawingHistory'

const stroke = (n: number): Stroke => ({ tool: 'pen', color: '#000', size: 3, points: [[n, n, 0.5]] })

describe('pageHistory', () => {
  it('undoes and redoes changes in order', () => {
    let h = startHistory([[]])
    h = pageHistory(h, { type: 'change', pages: [[stroke(1)]] })
    h = pageHistory(h, { type: 'change', pages: [[stroke(1), stroke(2)]] })
    h = pageHistory(h, { type: 'undo' })
    expect(h.pages).toEqual([[stroke(1)]])
    h = pageHistory(h, { type: 'undo' })
    expect(h.pages).toEqual([[]])
    h = pageHistory(h, { type: 'redo' })
    expect(h.pages).toEqual([[stroke(1)]])
  })

  it('drops undone steps once something new is drawn', () => {
    let h = pageHistory(startHistory([[]]), { type: 'change', pages: [[stroke(1)]] })
    h = pageHistory(h, { type: 'undo' })
    h = pageHistory(h, { type: 'change', pages: [[stroke(2)]] })
    expect(h.future).toEqual([])
    expect(pageHistory(h, { type: 'redo' })).toBe(h)
  })

  it('does nothing with nothing to undo', () => {
    const h = startHistory([[]])
    expect(pageHistory(h, { type: 'undo' })).toBe(h)
  })

  it('keeps at most HISTORY_LIMIT steps', () => {
    let h = startHistory([[]])
    for (let i = 0; i < HISTORY_LIMIT + 10; i++) h = pageHistory(h, { type: 'change', pages: [[stroke(i)]] })
    expect(h.past).toHaveLength(HISTORY_LIMIT)
  })
})
