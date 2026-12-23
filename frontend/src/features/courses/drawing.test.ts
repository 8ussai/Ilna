// Drawn notes: reading old and broken saves, and the eraser.
import { describe, expect, it } from 'vitest'
import { MAX_DRAWING_PAGES, parseDrawing, serializeDrawing, strokeHit, type Stroke } from './drawing'

const stroke: Stroke = { tool: 'pen', color: '#000000', size: 6, points: [[0, 0, 0.5], [100, 0, 0.5]] }

describe('parseDrawing', () => {
  it('reads an old one-page note', () => {
    const drawing = parseDrawing(JSON.stringify({ strokes: [stroke], background: 'grid' }))
    expect(drawing.pages).toHaveLength(1)
    expect(drawing.background).toBe('grid')
  })

  it('opens anything unreadable as an empty page', () => {
    expect(parseDrawing('not json').pages).toEqual([{ strokes: [] }])
    expect(parseDrawing('{"pages": []}').pages).toEqual([{ strokes: [] }])
  })

  it('drops broken strokes and extra pages', () => {
    const pages = Array.from({ length: MAX_DRAWING_PAGES + 5 }, () => ({ strokes: [stroke, { points: [] }] }))
    const drawing = parseDrawing(JSON.stringify({ pages }))
    expect(drawing.pages).toHaveLength(MAX_DRAWING_PAGES)
    expect(drawing.pages[0].strokes).toHaveLength(1)
  })

  it('reads back what it saved, rounded', () => {
    const saved = serializeDrawing({ ...parseDrawing('{}'), pages: [{ strokes: [{ ...stroke, points: [[1.234, 5.678, 0.4567]] }] }] })
    expect(parseDrawing(saved).pages[0].strokes[0].points).toEqual([[1.2, 5.7, 0.46]])
  })
})

describe('strokeHit', () => {
  it('touches a stroke near its line and misses it far away', () => {
    expect(strokeHit(stroke, 50, 4, 2)).toBe(true)
    expect(strokeHit(stroke, 50, 40, 2)).toBe(false)
  })
})
