import { useEffect, useState } from "react"
import { BriefcaseIcon, CalendarIcon, CheckIcon, MapPinIcon } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { toast } from "@/components/ui/toast"
import { api, errorMessage } from "@/lib/api"
import type { SavedResume, Vacancy } from "@/lib/types"

const MODEL_LABEL: Record<string, string> = { presencial: "Presencial", hibrido: "Híbrido", remoto: "Remoto" }

const date = (iso: string) => new Date(iso).toLocaleDateString("pt-BR")

function Tags({ vacancy }: { vacancy: Vacancy }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {vacancy.work_model && (
        <Badge variant="secondary">
          <BriefcaseIcon />
          {MODEL_LABEL[vacancy.work_model] ?? vacancy.work_model}
        </Badge>
      )}
      {vacancy.location && (
        <Badge variant="outline">
          <MapPinIcon />
          {vacancy.location.city}, {vacancy.location.state}
        </Badge>
      )}
      {vacancy.expires_at && (
        <Badge variant="outline">
          <CalendarIcon />
          até {date(vacancy.expires_at)}
        </Badge>
      )}
    </div>
  )
}

/** Escolhe um currículo salvo e envia a candidatura. */
function ApplyDialog({ vacancy, open, onClose, onSent }: { vacancy: Vacancy; open: boolean; onClose: () => void; onSent: () => void }) {
  const [resumes, setResumes] = useState<SavedResume[] | null>(null)
  const [chosen, setChosen] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!open) return
    setResumes(null)
    setChosen(null)
    api.savedResumes
      .list()
      .then(setResumes)
      .catch((error) => {
        setResumes([])
        toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
      })
  }, [open])

  async function send() {
    if (chosen === null) return
    setBusy(true)
    try {
      await api.resumes.create(vacancy.id, chosen)
      toast.add({ title: "Candidatura enviada", type: "success" })
      onSent()
      onClose()
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="sm:max-w-sm">
        <DialogHeader>
          <DialogTitle>Candidatar-se</DialogTitle>
          <DialogDescription>Escolha o currículo para a vaga {vacancy.name}.</DialogDescription>
        </DialogHeader>
        {resumes === null ? (
          <Skeleton className="h-20" />
        ) : resumes.length === 0 ? (
          <p className="text-sm text-muted-foreground">Você ainda não tem currículos salvos.</p>
        ) : (
          <div className="flex max-h-64 flex-col gap-2 overflow-y-auto">
            {resumes.map((r) => (
              <label key={r.id} className="flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm hover:bg-muted">
                <input type="radio" name="resume" checked={chosen === r.id} onChange={() => setChosen(r.id)} className="accent-primary" />
                <span className="truncate">{r.title}</span>
              </label>
            ))}
          </div>
        )}
        <DialogFooter>
          <Button type="button" disabled={chosen === null || busy} onClick={send}>
            {busy && <Spinner data-icon="inline-start" />}
            Enviar currículo
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** O cartão de uma vaga que o assistente encontrou. */
export function VacancyCard({ id, title }: { id: number; title: string }) {
  const [vacancy, setVacancy] = useState<Vacancy | null>(null)
  const [gone, setGone] = useState(false)
  const [details, setDetails] = useState(false)
  const [applying, setApplying] = useState(false)
  const [sent, setSent] = useState(false)

  useEffect(() => {
    let current = true
    api.vacancies
      .get(id)
      .then((found) => current && setVacancy(found))
      .catch(() => current && setGone(true))
    return () => {
      current = false
    }
  }, [id])

  if (gone) return <p className="rounded-xl border p-3 text-sm text-muted-foreground">A vaga “{title}” não está mais disponível.</p>
  if (!vacancy) return <Skeleton className="h-36 w-full max-w-md rounded-xl" />
  const expired = !!vacancy.expires_at && new Date(vacancy.expires_at) <= new Date()

  return (
    <article className="flex w-full max-w-md flex-col gap-3 rounded-xl border bg-background p-4 shadow-sm">
      <header className="flex items-center gap-3">
        {vacancy.has_photo ? (
          <img src={api.vacancies.photoUrl(vacancy.id)} alt="" className="size-11 shrink-0 rounded-lg border object-cover" />
        ) : (
          <span className="flex size-11 shrink-0 items-center justify-center rounded-lg bg-muted">
            <BriefcaseIcon className="size-5 text-muted-foreground" />
          </span>
        )}
        <div className="min-w-0">
          <h3 className="truncate text-sm font-semibold">{vacancy.name}</h3>
          <p className="truncate text-xs text-muted-foreground">{vacancy.company_name}</p>
        </div>
      </header>
      <Tags vacancy={vacancy} />
      <p className="line-clamp-2 text-sm text-muted-foreground">{vacancy.description}</p>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="outline" size="sm" onClick={() => setDetails(true)}>
          Ver
        </Button>
        <Button type="button" size="sm" disabled={sent || expired} onClick={() => setApplying(true)}>
          {sent && <CheckIcon data-icon="inline-start" />}
          {sent ? "Enviada" : expired ? "Encerrada" : "Candidatar-se"}
        </Button>
      </div>

      <Dialog open={details} onOpenChange={setDetails}>
        <DialogContent className="max-h-[85svh] overflow-y-auto sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>{vacancy.name}</DialogTitle>
            <DialogDescription>
              {[vacancy.company_name, vacancy.niche].filter(Boolean).join(" · ")}
            </DialogDescription>
          </DialogHeader>
          <Tags vacancy={vacancy} />
          {(
            [
              ["Descrição", vacancy.description],
              ["Requisitos", vacancy.requirements],
              ["Responsabilidades", vacancy.responsibilities],
              ["Etapas", vacancy.stages.join(" → ")],
            ] as const
          ).map(
            ([label, value]) =>
              value && (
                <section key={label} className="flex flex-col gap-1">
                  <h4 className="text-sm font-medium">{label}</h4>
                  <p className="text-sm whitespace-pre-wrap text-muted-foreground">{value}</p>
                </section>
              ),
          )}
          <DialogFooter>
            <Button
              type="button"
              disabled={sent || expired}
              onClick={() => {
                setDetails(false)
                setApplying(true)
              }}
            >
              {sent ? "Enviada" : expired ? "Encerrada" : "Candidatar-se"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ApplyDialog vacancy={vacancy} open={applying} onClose={() => setApplying(false)} onSent={() => setSent(true)} />
    </article>
  )
}
