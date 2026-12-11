import { onBeforeUnmount, onMounted, ref } from 'vue'

/** Vrai tant que la requête média correspond (ex. '(max-width: 640px)'), mis à jour quand la fenêtre change. */
export function useMediaQuery(query) {
  const matches = ref(typeof window !== 'undefined' && !!window.matchMedia?.(query).matches)
  let list = null
  const update = (event) => {
    matches.value = event.matches
  }
  onMounted(() => {
    list = window.matchMedia?.(query) ?? null
    if (!list) return
    matches.value = list.matches
    list.addEventListener('change', update)
  })
  onBeforeUnmount(() => list?.removeEventListener('change', update))
  return matches
}
