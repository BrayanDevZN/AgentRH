import { EyeIcon, PlusIcon, Trash2Icon } from "lucide-react"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { formatDate } from "@/lib/format"
import type { SavedSearch } from "@/lib/types"

type Props = {
  searches: SavedSearch[]
  /** O que cada busca devolve, para a contagem. */
  noun: "vaga" | "currículo"
  viewLabel: string
  onOpen: (search: SavedSearch) => void
  onView: (search: SavedSearch) => void
  onNew: () => void
  onDelete: (search: SavedSearch) => void
}

/** As buscas já feitas, com o botão para começar outra. */
export function SearchHistoryList({ searches, noun, viewLabel, onOpen, onView, onNew, onDelete }: Props) {
  return (
    <div className="flex flex-col gap-3">
      <Button className="self-start" onClick={onNew}>
        <PlusIcon data-icon="inline-start" />
        Nova busca
      </Button>
      {searches.map((s) => (
        <Card key={s.id} className="flex-row flex-wrap items-center gap-3 p-4">
          <div className="min-w-0 flex-1">
            <p className="truncate font-medium">{s.title}</p>
            <p className="text-sm text-muted-foreground">
              {s.count} {s.count === 1 ? noun : `${noun}s`} · atualizada em {formatDate(s.updated_at)}
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={() => onView(s)}>
            <EyeIcon data-icon="inline-start" />
            {viewLabel}
          </Button>
          <Button size="sm" onClick={() => onOpen(s)}>
            Abrir busca
          </Button>
          <AlertDialog>
            <AlertDialogTrigger
              render={<Button variant="ghost" size="icon-sm" aria-label={`Excluir a busca ${s.title}`} />}
            >
              <Trash2Icon />
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Excluir esta busca?</AlertDialogTitle>
                <AlertDialogDescription>
                  A busca &quot;{s.title}&quot; e o resultado guardado dela serão apagados. Não dá para desfazer.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancelar</AlertDialogCancel>
                <AlertDialogAction variant="destructive" onClick={() => onDelete(s)}>
                  Excluir busca
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </Card>
      ))}
    </div>
  )
}
