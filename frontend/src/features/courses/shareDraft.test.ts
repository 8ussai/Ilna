// The share dialog's draft: what it reads from the saved settings and when it counts as changed.
import { describe, expect, it } from 'vitest'
import type { Sharing } from '../../api/courseSharing'
import { changed, draftFrom, toRequest } from './shareDraft'

const ali = { id: 7, username: 'ali', first_name: 'Ali', last_name: 'H', is_premium: false }
const saved: Sharing = {
  share_code: 'ABC123',
  is_public: false,
  notes_downloadable: true,
  members_count: 2,
  shares: [
    { id: 1, target_type: 'major', user: null },
    { id: 2, target_type: 'user', user: ali },
    { id: 3, target_type: 'university', user: null },
  ],
}

describe('share draft', () => {
  it('reads groups in a fixed order and people from the shares', () => {
    const draft = draftFrom(saved)
    expect(draft.groups).toEqual(['university', 'major'])
    expect(draft.people).toEqual([ali])
    expect(toRequest(draft)).toEqual({ is_public: false, notes_downloadable: true, groups: ['university', 'major'], user_ids: [7] })
  })

  it('ignores the order of groups', () => {
    const draft = draftFrom(saved)
    expect(changed({ ...draft, groups: ['major', 'university'] }, draft)).toBe(false)
  })

  it('sees a changed group, person or switch', () => {
    const draft = draftFrom(saved)
    expect(changed({ ...draft, groups: ['major'] }, draft)).toBe(true)
    expect(changed({ ...draft, people: [] }, draft)).toBe(true)
    expect(changed({ ...draft, isPublic: true }, draft)).toBe(true)
    expect(changed({ ...draft, notesDownloadable: false }, draft)).toBe(true)
  })
})
