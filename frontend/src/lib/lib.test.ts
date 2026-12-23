// The small helpers in src/lib. Run with `npm test`.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { accentColors, isCustomAccent } from './accent'
import { formatBytes } from './bytes'
import { formatDuration, parseServerDate } from './dates'
import { isStrongPassword } from './password'
import { coursePath, postPath, routeFromPath, routePath } from './tabs'
import { applyVote } from './votes'

describe('isStrongPassword', () => {
  it('needs every rule the backend checks', () => {
    expect(isStrongPassword('Passw0rd!')).toBe(true)
    expect(isStrongPassword('passw0rd!')).toBe(false)
    expect(isStrongPassword('Password!')).toBe(false)
    expect(isStrongPassword('Passw0rd')).toBe(false)
    expect(isStrongPassword('Pa0!')).toBe(false)
  })
})

describe('applyVote', () => {
  it('adds, flips and takes back a vote like the backend', () => {
    const added = applyVote({ my_vote: 0, votes_count: 4 }, 1)
    expect(added).toEqual({ my_vote: 1, votes_count: 5 })
    const flipped = applyVote(added, -1)
    expect(flipped).toEqual({ my_vote: -1, votes_count: 3 })
    expect(applyVote(flipped, -1)).toEqual({ my_vote: 0, votes_count: 4 })
  })
})

describe('formatBytes', () => {
  it('uses binary units and moves up a unit before showing 1024', () => {
    expect(formatBytes(512, 'en')).toBe('512 byte')
    expect(formatBytes(1536, 'en')).toBe('1.5 kB')
    expect(formatBytes(1024 ** 3 - 1, 'en')).toBe('1 GB')
  })
})

describe('dates', () => {
  it('reads server times as UTC', () => {
    expect(parseServerDate('2026-10-22T10:00:00').toISOString()).toBe('2026-10-22T10:00:00.000Z')
    expect(parseServerDate('2026-10-22T10:00:00+02:00').toISOString()).toBe('2026-10-22T08:00:00.000Z')
  })

  it('formats durations like a media player', () => {
    expect(formatDuration(75)).toBe('1:15')
    expect(formatDuration(3725)).toBe('1:02:05')
    expect(formatDuration(-5)).toBe('0:00')
  })
})

describe('accent colors', () => {
  it('knows a custom color from a preset', () => {
    expect(isCustomAccent('#12ab9F')).toBe(true)
    expect(isCustomAccent('teal')).toBe(false)
    expect(isCustomAccent('#123')).toBe(false)
  })

  it('falls back to the default for unknown presets', () => {
    expect(accentColors('nope')).toEqual(accentColors('blue'))
  })

  it('darkens a too-light custom color for the light theme', () => {
    expect(accentColors('#ffff00').light.accent).not.toBe('#ffff00')
  })
})

describe('routes', () => {
  // puts the page at an address, for routeFromPath
  function visit(pathname: string, hash = '') {
    vi.stubGlobal('window', { location: { pathname, hash } })
  }

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('builds addresses', () => {
    expect(postPath(5)).toBe('/post/5')
    expect(postPath(5, 9)).toBe('/post/5#reply-9')
    expect(coursePath(3, 'quizzes', 7)).toBe('/course/3#quizzes-7')
    expect(routePath({ kind: 'settings', page: 'home' })).toBe('/settings')
  })

  it('reads addresses back', () => {
    visit('/post/12', '#reply-4')
    expect(routeFromPath()).toEqual({ kind: 'post', postId: 12, replyId: 4 })
    visit('/course/3', '#summaries-8')
    expect(routeFromPath()).toEqual({ kind: 'course', courseId: 3, section: 'summaries', itemId: 8 })
  })

  it('keeps old links working', () => {
    visit('/course/3', '#voice')
    expect(routeFromPath()).toMatchObject({ section: 'recordings' })
    visit('/settings/friends')
    expect(routeFromPath()).toEqual({ kind: 'drawer', page: 'friends' })
  })

  it('sends unknown addresses to General', () => {
    visit('/nowhere')
    expect(routeFromPath()).toEqual({ kind: 'tab', tab: 'general' })
  })
})
