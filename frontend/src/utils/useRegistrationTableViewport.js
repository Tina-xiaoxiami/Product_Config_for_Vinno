import { ref, watch, watchEffect } from 'vue'

export function useRegistrationTableViewport({ region, controls, table, page, rows }) {
  const maxHeight = ref(280)

  watchEffect(onCleanup => {
    const element = region.value
    const header = controls.value
    if (!element || !header) return

    const workspace = element.closest('.workspace-content')
    const measure = () => {
      if (!element.getClientRects().length) return
      const viewport = workspace?.getBoundingClientRect()
      const bottom = Math.min(window.innerHeight, viewport?.bottom ?? window.innerHeight)
      const top = Math.max(element.getBoundingClientRect().top, viewport?.top ?? 0)
      // Leave room for the pager and the enclosing panel's lower padding.
      maxHeight.value = Math.max(160, Math.floor(bottom - top - 64))
    }

    measure()
    window.addEventListener('resize', measure)
    const observer = new ResizeObserver(measure)
    observer.observe(header)
    const panel = element.closest('.overseas-panel')
    if (panel) observer.observe(panel)
    if (workspace) observer.observe(workspace)
    onCleanup(() => {
      observer.disconnect()
      window.removeEventListener('resize', measure)
    })
  }, { flush: 'post' })

  watch([page, rows], () => table.value?.setScrollTop(0), { flush: 'post' })
  return maxHeight
}
