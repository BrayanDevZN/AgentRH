import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"

type Props = {
  progress: { done: number; total: number } | null
  /** O que está sendo processado, no plural, e o gênero para a concordância. */
  noun: "vagas" | "currículos"
}

/** Fica na tela enquanto a busca não termina: quantos itens a IA já processou e o lugar dos próximos resultados. */
export function SearchProgress({ progress, noun }: Props) {
  const total = progress?.total ?? 0
  const done = progress?.done ?? 0
  const end = noun === "vagas" ? "as" : "os"
  return (
    <div className="flex flex-col gap-3">
      <Card className="gap-3 p-4">
        <p className="flex items-center gap-2 text-sm font-medium" role="status">
          <Spinner />
          {total > 0 ? `${done} de ${total} ${noun} processad${end}` : `Procurando ${noun} parecid${end}...`}
        </p>
        {total > 0 && (
          <div className="h-2 overflow-hidden rounded-full bg-muted" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done}>
            <div className="h-full rounded-full bg-primary transition-[width] duration-500" style={{ width: `${(done / total) * 100}%` }} />
          </div>
        )}
      </Card>
      {(total === 0 || done < total) && <Skeleton className="h-24 rounded-lg" />}
    </div>
  )
}
