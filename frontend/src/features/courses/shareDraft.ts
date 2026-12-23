import type { ShareGroup, Sharing, SharingDraft } from '../../api/courseSharing'
import type { CourseOwner } from '../../api/courses'

export const GROUPS: ShareGroup[] = ['university', 'college', 'major', 'friends']

// what the share dialog shows and changes; nothing is saved until Share is pressed
export type Draft = { isPublic: boolean; notesDownloadable: boolean; groups: ShareGroup[]; people: CourseOwner[] }

// the saved settings, as a draft to edit
export function draftFrom(sharing: Sharing): Draft {
  return {
    isPublic: sharing.is_public,
    notesDownloadable: sharing.notes_downloadable,
    groups: GROUPS.filter((g) => sharing.shares.some((s) => s.target_type === g)),
    people: sharing.shares.flatMap((s) => (s.target_type === 'user' && s.user ? [s.user] : [])),
  }
}

// the draft as the server takes it
export function toRequest(draft: Draft): SharingDraft {
  return {
    is_public: draft.isPublic,
    notes_downloadable: draft.notesDownloadable,
    groups: draft.groups,
    user_ids: draft.people.map((p) => p.id),
  }
}

// whether the draft differs from what's saved; the order of groups and people doesn't matter
export function changed(draft: Draft, saved: Draft) {
  const a = toRequest(draft)
  const b = toRequest(saved)
  return (
    a.is_public !== b.is_public ||
    a.notes_downloadable !== b.notes_downloadable ||
    [...a.groups].sort().join() !== [...b.groups].sort().join() ||
    [...a.user_ids].sort().join() !== [...b.user_ids].sort().join()
  )
}
