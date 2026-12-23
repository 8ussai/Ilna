// Links in posts: only http(s) may ever become a link.
import { describe, expect, it } from 'vitest'
import { formatNamedLink, namedLinkHref, plainLinkText, safeHref } from './links'

describe('safeHref', () => {
  it('lets http and https through', () => {
    expect(safeHref('https://example.com/a')).toBe('https://example.com/a')
    expect(safeHref('www.example.com')).toBe('https://www.example.com/')
  })

  it('never lets a script or data address through', () => {
    expect(safeHref('javascript:alert(1)')).toBeNull()
    expect(safeHref('JaVaScRiPt:alert(1)')).toBeNull()
    expect(safeHref('data:text/html,<script>alert(1)</script>')).toBeNull()
  })
})

describe('named links', () => {
  it('adds https to a bare host, and keeps plain words as text', () => {
    expect(namedLinkHref('example.com/x')).toBe('https://example.com/x')
    expect(namedLinkHref('see')).toBeNull()
  })

  it('drops brackets and line breaks from the shown text', () => {
    expect(formatNamedLink('a [b]\nc', 'https://x.com')).toBe('[a b c](https://x.com)')
    expect(formatNamedLink('  ', 'https://x.com')).toBe('[https://x.com](https://x.com)')
  })

  it('shows only the text where links are not shown', () => {
    expect(plainLinkText('see [the notes](https://x.com) now')).toBe('see the notes now')
    expect(plainLinkText('cut off [the notes](https://x.c')).toBe('cut off the notes')
  })
})
