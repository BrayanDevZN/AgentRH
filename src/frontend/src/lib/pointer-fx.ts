import { useEffect } from "react"

/**
 * Efeitos que seguem o cursor, sem estado no React:
 * - todo `[data-slot=card]` recebe --mx/--my (o brilho que acompanha o mouse);
 * - todo `[data-tilt]` se inclina em 3D em direção ao cursor.
 */
export function usePointerFx() {
  useEffect(() => {
    if (!window.matchMedia("(hover: hover)").matches || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return

    let frame = 0
    function onMove(event: PointerEvent) {
      const target = event.target
      if (!(target instanceof Element)) return
      const card = target.closest<HTMLElement>('[data-slot="card"]')
      if (!card) return
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        const rect = card.getBoundingClientRect()
        const x = event.clientX - rect.left
        const y = event.clientY - rect.top
        card.style.setProperty("--mx", `${x}px`)
        card.style.setProperty("--my", `${y}px`)
        if (card.hasAttribute("data-tilt")) {
          card.style.setProperty("--ry", `${(x / rect.width - 0.5) * 10}deg`)
          card.style.setProperty("--rx", `${(0.5 - y / rect.height) * 10}deg`)
        }
      })
    }
    function onLeave(event: PointerEvent) {
      const target = event.target
      if (!(target instanceof Element)) return
      const card = target.closest<HTMLElement>("[data-tilt]")
      if (!card || (event.relatedTarget instanceof Node && card.contains(event.relatedTarget))) return
      card.style.setProperty("--rx", "0deg")
      card.style.setProperty("--ry", "0deg")
    }

    document.addEventListener("pointermove", onMove, { passive: true })
    document.addEventListener("pointerout", onLeave, { passive: true })
    return () => {
      cancelAnimationFrame(frame)
      document.removeEventListener("pointermove", onMove)
      document.removeEventListener("pointerout", onLeave)
    }
  }, [])
}
