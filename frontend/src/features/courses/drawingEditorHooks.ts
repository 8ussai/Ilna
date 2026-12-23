import { useEffect, useLayoutEffect, useRef, useState } from 'react'

// the height of the app's sticky header, so the drawing toolbar can stick just under it
export function useAppHeaderHeight() {
  const [height, setHeight] = useState(0)
  useLayoutEffect(() => {
    const header = document.querySelector<HTMLElement>('[data-app-header]')
    if (!header) return
    const observer = new ResizeObserver(() => setHeight(header.offsetHeight))
    observer.observe(header)
    return () => observer.disconnect()
  }, [])
  return height
}

type EditorActions = { undo: () => void; redo: () => void; save: () => Promise<boolean> }

// Ctrl+Z undoes, Ctrl+Y or Ctrl+Shift+Z redoes, Ctrl+S saves; the actions are read through a ref so the listener is added once
export function useEditorShortcuts(actions: EditorActions) {
  const latest = useRef(actions)
  useLayoutEffect(() => {
    latest.current = actions
  })
  useEffect(() => {
    // runs the shortcut a key press asks for
    function onKey(e: KeyboardEvent) {
      if (!(e.ctrlKey || e.metaKey)) return
      // typing in the title keeps the browser's own text undo
      const inField = e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement
      const key = e.key.toLowerCase()
      if (key === 's') {
        e.preventDefault()
        void latest.current.save()
      } else if (!inField && key === 'z') {
        e.preventDefault()
        if (e.shiftKey) latest.current.redo()
        else latest.current.undo()
      } else if (!inField && key === 'y') {
        e.preventDefault()
        latest.current.redo()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
}

// closing or reloading the tab with unsaved changes asks first
export function useWarnBeforeUnload(unsaved: boolean) {
  useEffect(() => {
    if (!unsaved) return
    // warns before leaving the page with unsaved changes
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [unsaved])
}
