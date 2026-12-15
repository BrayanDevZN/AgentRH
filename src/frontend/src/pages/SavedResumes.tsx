import { useEffect, useState, type FormEvent } from "react"
import { Link } from "react-router-dom"
import { BriefcaseBusinessIcon, DownloadIcon, FileTextIcon, MoreHorizontalIcon, PencilIcon, PlusIcon, Trash2Icon } from "lucide-react"
import { PageHeader } from "@/components/PageHeader"
import { SavedResumeForm } from "@/components/SavedResumeForm"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { toast } from "@/components/ui/toast"
import { api, errorMessage } from "@/lib/api"
import { formatDate } from "@/lib/format"
import type { SavedResume } from "@/lib/types"
import { useQuery } from "@/lib/use-query"

function RenameDialog({ saved, onClose, onDone }: { saved: SavedResume | null; onClose: () => void; onDone: () => void }) {
  const [title, setTitle] = useState("")
  const [busy, setBusy] = useState(false)
  useEffect(() => setTitle(saved?.title ?? ""), [saved])

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!saved || !title.trim()) return
    setBusy(true)
    try {
      await api.savedResumes.rename(saved.id, title.trim())
      toast.add({ title: "Currículo renomeado", type: "success" })
      onClose()
      onDone()
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={saved !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <DialogHeader>
            <DialogTitle>Renomear currículo</DialogTitle>
            <DialogDescription>{saved?.file_name}</DialogDescription>
          </DialogHeader>
          <Input required maxLength={80} value={title} onChange={(e) => setTitle(e.target.value)} />
          <DialogFooter>
            <Button type="submit" disabled={busy || !title.trim()}>
              Salvar
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export default function SavedResumes() {
  const { data, reload } = useQuery(() => api.savedResumes.list())
  const [creating, setCreating] = useState(false)
  const [renaming, setRenaming] = useState<SavedResume | null>(null)
  const [deleting, setDeleting] = useState<SavedResume | null>(null)

  async function download(saved: SavedResume) {
    try {
      await api.savedResumes.download(saved)
    } catch (error) {
      toast.add({ title: "Não foi possível baixar", description: errorMessage(error), type: "error" })
    }
  }

  async function confirmDelete() {
    if (!deleting) return
    try {
      await api.savedResumes.remove(deleting.id)
      toast.add({ title: "Currículo excluído", description: "As candidaturas já enviadas não são afetadas.", type: "success" })
      setDeleting(null)
      reload()
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    }
  }

  return (
    <>
      <PageHeader
        title="Meus currículos"
        description="Guarde seus currículos com um nome e escolha qual enviar ao se candidatar."
        actions={
          <Button onClick={() => setCreating(true)}>
            <PlusIcon data-icon="inline-start" />
            Novo currículo
          </Button>
        }
      />

      {data === null || data === undefined ? (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-28 rounded-xl" />
          ))}
        </div>
      ) : data.length === 0 ? (
        <Empty className="border">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <FileTextIcon />
            </EmptyMedia>
            <EmptyTitle>Nenhum currículo salvo</EmptyTitle>
            <EmptyDescription>Cadastre o primeiro para poder se candidatar às vagas.</EmptyDescription>
          </EmptyHeader>
          <Button onClick={() => setCreating(true)}>
            <PlusIcon data-icon="inline-start" />
            Cadastrar currículo
          </Button>
        </Empty>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {data.map((saved) => (
            <Card key={saved.id} className="flex-row items-start gap-3 p-4">
              <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                <FileTextIcon className="size-5" />
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{saved.title}</p>
                <p className="truncate text-sm text-muted-foreground">{saved.file_name}</p>
                <p className="mt-1 text-xs text-muted-foreground">Salvo em {formatDate(saved.created_at)}</p>
              </div>
              <DropdownMenu>
                <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" aria-label="Ações" />}>
                  <MoreHorizontalIcon />
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuGroup>
                    <DropdownMenuItem onClick={() => download(saved)}>
                      <DownloadIcon /> Baixar
                    </DropdownMenuItem>
                    <DropdownMenuItem onClick={() => setRenaming(saved)}>
                      <PencilIcon /> Renomear
                    </DropdownMenuItem>
                    <DropdownMenuItem variant="destructive" onClick={() => setDeleting(saved)}>
                      <Trash2Icon /> Excluir
                    </DropdownMenuItem>
                  </DropdownMenuGroup>
                </DropdownMenuContent>
              </DropdownMenu>
            </Card>
          ))}
        </div>
      )}

      {data && data.length > 0 && (
        <Button variant="link" className="mt-4 px-0" render={<Link to="/vagas" />}>
          <BriefcaseBusinessIcon data-icon="inline-start" />
          Escolher uma vaga
        </Button>
      )}

      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Novo currículo</DialogTitle>
            <DialogDescription>Escolha um nome para reconhecê-lo na hora de se candidatar.</DialogDescription>
          </DialogHeader>
          <SavedResumeForm
            onSaved={() => {
              setCreating(false)
              reload()
            }}
            onCancel={() => setCreating(false)}
          />
        </DialogContent>
      </Dialog>

      <RenameDialog saved={renaming} onClose={() => setRenaming(null)} onDone={reload} />

      <AlertDialog open={deleting !== null} onOpenChange={(open) => !open && setDeleting(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Excluir "{deleting?.title}"?</AlertDialogTitle>
            <AlertDialogDescription>
              O currículo salvo será apagado. As candidaturas que você já enviou com ele continuam como estão.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancelar</AlertDialogCancel>
            <AlertDialogAction onClick={confirmDelete}>Excluir</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
