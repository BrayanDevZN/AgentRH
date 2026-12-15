import { useEffect, useState } from "react"
import { cn } from "cn"

/**
 * Texto que "chega" aos poucos, como a resposta de uma IA em streaming.
 * Com várias frases, mostra uma de cada vez: escreve, espera e começa a próxima.
 * Quem reduz movimento no sistema vê a frase inteira, sem digitação.
 */
export function StreamingText({
  texts,
  speed = 28,
  hold = 2200,
  className,
}: {
  texts: string[]
  speed?: number
  hold?: number
  className?: string
}) {
  const [index, setIndex] = useState(0)
  const [count, setCount] = useState(0)
  const reduced = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches
  const current = texts[index % texts.length] ?? ""

  useEffect(() => {
    if (reduced) return
    if (count < current.length) {
      // Pequena variação no ritmo, para parecer tokens chegando.
      const timer = setTimeout(() => setCount((c) => Math.min(current.length, c + 1 + (Math.random() > 0.8 ? 1 : 0))), speed + Math.random() * 30)
      return () => clearTimeout(timer)
    }
    if (texts.length < 2) return
    const timer = setTimeout(() => {
      setIndex((i) => i + 1)
      setCount(0)
    }, hold)
    return () => clearTimeout(timer)
  }, [count, current, hold, reduced, speed, texts.length])

  const done = reduced || count >= current.length
  return (
    <span className={cn("inline", className)} aria-label={current}>
      <span aria-hidden="true">{reduced ? current : current.slice(0, count)}</span>
      <span
        aria-hidden="true"
        className={cn("ml-0.5 inline-block h-[1em] w-[2px] translate-y-[0.15em] rounded-full bg-primary", done ? "animate-[caret_1s_steps(1)_infinite]" : "")}
      />
    </span>
  )
}
