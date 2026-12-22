import { ArrowRightIcon, CompassIcon } from "lucide-react"
import { Link } from "react-router-dom"

/** Atalho que o assistente manda para uma tela do app. */
export function PageCard({ title, path }: { title: string; path: string }) {
  return (
    <Link
      to={path}
      className="group flex w-full max-w-sm items-center gap-3 rounded-xl border bg-background p-3 shadow-sm transition-colors hover:bg-muted"
    >
      <span className="bg-brand flex size-10 shrink-0 items-center justify-center rounded-lg text-primary-foreground">
        <CompassIcon className="size-5" />
      </span>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="truncate text-sm font-medium">{title}</span>
        <span className="text-xs text-muted-foreground">Ir para esta tela</span>
      </span>
      <ArrowRightIcon className="size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
    </Link>
  )
}
