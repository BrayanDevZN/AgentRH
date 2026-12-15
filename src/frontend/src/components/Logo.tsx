import { useId } from "react"
import { cn } from "cn"

/**
 * Símbolo do RhHub: um "R" desenhado como uma rede. A haste e a curva são o perfil
 * de uma pessoa; os dois pontos nas pontas são as conexões do hub (candidato e vaga).
 */
export function Logo({ className }: { className?: string }) {
  const id = useId()
  return (
    <svg viewBox="0 0 48 48" role="img" aria-label="RhHub" className={cn("size-8 shrink-0", className)}>
      <defs>
        <linearGradient id={`${id}-bg`} x1="4" y1="2" x2="44" y2="46" gradientUnits="userSpaceOnUse">
          <stop offset="0" style={{ stopColor: "var(--brand-from)" }} />
          <stop offset="0.55" style={{ stopColor: "var(--brand-via)" }} />
          <stop offset="1" style={{ stopColor: "var(--brand-to)" }} />
        </linearGradient>
        <linearGradient id={`${id}-shine`} x1="0" y1="0" x2="0" y2="48" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#fff" stopOpacity="0.38" />
          <stop offset="0.5" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="46" height="46" rx="14" fill={`url(#${id}-bg)`} />
      <rect x="1" y="1" width="46" height="46" rx="14" fill={`url(#${id}-shine)`} />
      <path
        d="M16 35V13h9.5a7.25 7.25 0 0 1 0 14.5H16m9.5 0L33 35"
        fill="none"
        stroke="#fff"
        strokeWidth="4.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="34.5" cy="36.5" r="3.6" fill="#ffd27a" stroke="#fff" strokeWidth="1.6" />
      <circle cx="34" cy="13" r="2.6" fill="#fff" fillOpacity="0.9" />
      <circle cx="34.5" cy="36.5" r="3.6" fill="none" stroke="#ffd27a" strokeWidth="1.2" className="origin-center animate-ping [transform-box:fill-box]" />
    </svg>
  )
}
