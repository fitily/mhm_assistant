import { onBeforeUnmount, ref } from 'vue'

export const MIN_WIDTH = 200
export const MAX_WIDTH = 480
export const DEFAULT_WIDTH = 270
const WIDTH_KEY = 'mhm_history_width'

const clampWidth = (value) => Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, Math.round(value)))

function readStoredWidth() {
  try {
    const stored = Number(localStorage.getItem(WIDTH_KEY))
    return stored ? clampWidth(stored) : DEFAULT_WIDTH
  } catch {
    return DEFAULT_WIDTH
  }
}

function storeWidth(value) {
  try {
    localStorage.setItem(WIDTH_KEY, String(value))
  } catch {
    /* stockage indisponible : la largeur reste valable pour la session */
  }
}

/** Largeur redimensionnable d'un panneau (souris, tactile, clavier), mémorisée dans le navigateur. */
export function useSidebarResize() {
  const width = ref(readStoredWidth())
  const resizing = ref(false)
  let startX = 0
  let startWidth = 0

  function resetBody() {
    document.body.style.cursor = ''
    document.body.style.userSelect = ''
  }

  function startResize(event) {
    startX = event.clientX
    startWidth = width.value
    resizing.value = true
    event.currentTarget.setPointerCapture?.(event.pointerId)
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
  }
  function moveResize(event) {
    if (resizing.value) width.value = clampWidth(startWidth + event.clientX - startX)
  }
  function endResize() {
    if (!resizing.value) return
    resizing.value = false
    resetBody()
    storeWidth(width.value)
  }
  function keyResize(event) {
    const step = event.shiftKey ? 40 : 10
    if (event.key === 'ArrowLeft') width.value = clampWidth(width.value - step)
    else if (event.key === 'ArrowRight') width.value = clampWidth(width.value + step)
    else return
    event.preventDefault()
    storeWidth(width.value)
  }
  function resetWidth() {
    width.value = DEFAULT_WIDTH
    storeWidth(width.value)
  }

  onBeforeUnmount(resetBody)

  return { width, resizing, startResize, moveResize, endResize, keyResize, resetWidth }
}
