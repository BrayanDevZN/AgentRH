import { useEffect, useRef, useState, type FormEvent } from "react"
import { Link } from "react-router-dom"
import { CalendarIcon, CheckCircle2Icon, EyeIcon, FileTextIcon, SparklesIcon, TriangleAlertIcon, UploadIcon } from "lucide-react"
import { EMPTY_PLACE, LocationFilters, type PlaceFilter } from "@/components/LocationFilters"
import { PageHeader } from "@/components/PageHeader"
import { SearchHistoryList } from "@/components/SearchHistoryList"
import { SearchProgress } from "@/components/SearchProgress"
import { SavedResumeForm } from "@/components/SavedResumeForm"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Textarea } from "@/components/ui/textarea"
import { Spinner } from "@/components/ui/spinner"
import { toast } from "@/components/ui/toast"
import { api, errorMessage } from "@/lib/api"
import { formatDate } from "@/lib/format"
import { WORK_MODEL_LABEL, type Recommendations, type Recommended, type SavedResume, type SavedSearch, type WorkModel } from "@/lib/types"

/** Faixa da similaridade: o cosseno do vetor raramente passa de 70%, então 60% já é uma ótima combinação. */
function band(percent: number) {
  if (percent >= 60) return { label: "Ótima combinação", text: "text-success", bar: "bg-success" }
  if (percent >= 45) return { label: "Boa combinação", text: "text-primary", bar: "bg-primary" }
  return { label: "Combinação razoável", text: "text-warning", bar: "bg-warning" }
}

function ScoreBar({ score }: { score: number }) {
  const percent = Math.max(0, Math.min(100, Math.round(score * 100)))
  const tone = band(percent)
  return (
    <div className="flex flex-col gap-1.5" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} aria-label="Similaridade com o currículo">
      <div className="flex items-baseline justify-between gap-2">
        <span className={`text-xs font-medium ${tone.text}`}>{tone.label}</span>
        <span className={`text-lg font-semibold leading-none tabular-nums ${tone.text}`}>
          {percent}
          <span className="text-xs font-medium">%</span>
        </span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-muted">
        <div className={`h-full rounded-full ${tone.bar} transition-[width] duration-700 ease-out`} style={{ width: `${Math.max(percent, 3)}%` }} />
      </div>
    </div>
  )
}

function Section({ title, text }: { title: string; text?: string }) {
  if (!text) return null
  return (
    <div className="flex flex-col gap-1">
      <h4 className="text-sm font-semibold">{title}</h4>
      <p className="whitespace-pre-line text-sm text-muted-foreground">{text}</p>
    </div>
  )
}

function StatusBadge({ item }: { item: Recommended }) {
  if (item.status === "sent") return <Badge className="bg-success/15 text-success"><CheckCircle2Icon /> Currículo enviado</Badge>
  if (item.status === "already") return <Badge variant="secondary">Você já se candidatou</Badge>
  if (item.status === "failed") {
    return <Badge variant="destructive" title={item.error}><TriangleAlertIcon /> Não enviado</Badge>
  }
  return null
}

export default function RecommendationsPage() {
  const [saved, setSaved] = useState<SavedResume[] | null>(null)
  const [selected, setSelected] = useState<number | null>(null)
  const [niche, setNiche] = useState("")
  const [workModel, setWorkModel] = useState<WorkModel | null>(null)
  const [place, setPlace] = useState<PlaceFilter>(EMPTY_PLACE)
  const [preferences, setPreferences] = useState("")
  const [creating, setCreating] = useState(false)
  const [applyToAll, setApplyToAll] = useState(false)
  const [busy, setBusy] = useState(false)
  const [applying, setApplying] = useState<number | null>(null)
  const [result, setResult] = useState<Recommendations | null>(null)
  const [viewing, setViewing] = useState<Recommended | null>(null)
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null)
  const search = useRef<AbortController | null>(null)
  const [history, setHistory] = useState<SavedSearch[]>([])
  const [listing, setListing] = useState(true) // começa no histórico; sem nenhuma busca, vai direto para o formulário

  function loadHistory() {
    return api.recommendations
      .searches()
      .then((list) => {
        setHistory(list)
        if (list.length === 0) setListing(false)
      })
      .catch((error) => {
        setListing(false)
        toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
      })
  }

  useEffect(() => {
    void loadHistory()
  }, [])

  async function deleteSearch(item: SavedSearch) {
    try {
      await api.recommendations.deleteSearch(item.id)
      toast.add({ title: "Busca excluída", type: "success" })
      await loadHistory()
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    }
  }

  const viewResume = (id: number) => window.open(`/api/saved-resumes/${id}/file?inline=true`, "_blank", "noopener")

  async function openSearch(item: SavedSearch) {
    reset()
    setListing(false)
    setCreating(false)
    setSelected(item.source_id)
    try {
      setResult({ sent: 0, failed: 0, vacancies: await api.recommendations.saved(item.id) })
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    }
  }

  // Sair da página cancela a busca: a API para de chamar a IA.
  useEffect(() => () => search.current?.abort(), [])

  // Os currículos vêm dos salvos. Sem nenhum, a página já pede para cadastrar o primeiro.
  useEffect(() => {
    api.savedResumes
      .list()
      .then((list) => {
        setSaved(list)
        setSelected(list[0]?.id ?? null)
        setCreating(list.length === 0)
      })
      .catch((error) => toast.add({ title: "Erro", description: errorMessage(error), type: "error" }))
  }, [])

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    void run(false)
  }

  async function run(refresh: boolean) {
    if (selected === null) return
    search.current?.abort()
    const controller = new AbortController()
    search.current = controller
    setBusy(true)
    setProgress(null)
    setResult({ sent: 0, failed: 0, vacancies: [] })
    try {
      await api.recommendations.find(
        selected,
        applyToAll,
        refresh,
        (update) => {
          if (controller.signal.aborted) return
          if (update.type === "existing") {
            toast.add({ title: "Você já fez essa busca", description: "A busca existente vai ser atualizada." })
          }
          if (update.type === "progress") setProgress({ done: update.done, total: update.total })
          if (update.type === "results") {
            setProgress({ done: update.done, total: update.total })
            setResult((current) => current && {
              ...current,
              vacancies: [...current.vacancies, ...update.vacancies].sort((a, b) => b.score - a.score), // da mais para a menos parecida
            })
          }
          if (update.type !== "done") return
          setResult((current) => current && { ...current, sent: update.sent, failed: update.failed })
          if (applyToAll && update.sent > 0) {
            toast.add({
              title: `Currículo enviado para ${update.sent} ${update.sent === 1 ? "vaga" : "vagas"}`,
              description: "A IA está analisando. Acompanhe em Minhas candidaturas.",
              type: "success",
            })
          }
          if (update.failed > 0) {
            toast.add({ title: `${update.failed} candidatura(s) não foram enviadas`, description: "Veja os avisos nas vagas.", type: "error" })
          }
          if (update.unevaluated > 0) {
            toast.add({ title: `${update.unevaluated} vaga(s) não puderam ser avaliadas`, description: "Busque de novo em instantes.", type: "error" })
          }
        },
        controller.signal,
        { niche: niche.trim(), workModel: workModel ?? "", state: place.uf,
          city: place.city?.name ?? "",
          neighborhood: place.neighborhood.trim(),
          street: place.street.trim(),
          zipCode: place.zip.trim(),
          preferences: preferences.trim(),
        },
      )
    } catch (error) {
      if (!controller.signal.aborted) toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    } finally {
      if (search.current === controller) {
        setBusy(false)
        setProgress(null)
      }
    }
  }

  /** Trocar de currículo descarta a busca em andamento e o resultado dela. */
  function reset() {
    search.current?.abort()
    search.current = null
    setBusy(false)
    setProgress(null)
    setResult(null)
  }

  async function applyTo(item: Recommended) {
    if (selected === null) return
    setApplying(item.id)
    try {
      await api.resumes.create(item.id, selected)
      setResult((current) =>
        current && {
          ...current,
          sent: current.sent + 1,
          vacancies: current.vacancies.map((v) => (v.id === item.id ? { ...v, status: "sent" } : v)),
        },
      )
      toast.add({ title: "Currículo enviado", description: item.name, type: "success" })
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    } finally {
      setApplying(null)
    }
  }

  return (
    <>
      <PageHeader
        title="Vagas para você"
        description="Escolha um dos seus currículos salvos e veja as vagas que mais combinam com ele. Nada é enviado para as empresas sem a sua escolha."
      />

      {listing && (
        <SearchHistoryList
          searches={history}
          noun="vaga"
          viewLabel="Ver currículo"
          onOpen={openSearch}
          onDelete={deleteSearch}
          onView={(s) => viewResume(s.source_id)}
          onNew={() => {
            reset()
            setListing(false)
          }}
        />
      )}

      {!listing && (history.length > 0 || result) && (
        <div className="flex flex-wrap gap-2">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              reset()
              setListing(true)
              void loadHistory()
            }}
          >
            Minhas buscas
          </Button>
          {result && selected !== null && (
            <>
              <Button variant="outline" size="sm" disabled={busy} onClick={() => run(true)}>
                Atualizar busca
              </Button>
              <Button variant="outline" size="sm" onClick={() => viewResume(selected)}>
                <EyeIcon data-icon="inline-start" />
                Ver currículo
              </Button>
            </>
          )}
        </div>
      )}

      {!listing && (
      <Card>
        <CardContent>
          {saved === null ? (
            <Skeleton className="h-24 rounded-lg" />
          ) : creating ? (
            <div className="flex flex-col gap-3">
              <p className="text-sm text-muted-foreground">
                {saved.length === 0
                  ? "Você ainda não tem currículos salvos. Cadastre o primeiro para achar vagas."
                  : "Cadastre um novo currículo."}
              </p>
              <SavedResumeForm
                onSaved={(created) => {
                  setSaved([created, ...saved])
                  setSelected(created.id)
                  setCreating(false)
                  reset()
                }}
                onCancel={saved.length > 0 ? () => setCreating(false) : undefined}
              />
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="flex flex-col gap-4">
              <Field>
                <FieldLabel htmlFor="recommend-resume">Currículo</FieldLabel>
                <Select
                  items={saved.map((r) => ({ value: String(r.id), label: r.title }))}
                  value={selected === null ? null : String(selected)}
                  onValueChange={(value) => {
                    setSelected(value ? Number(value) : null)
                    reset()
                  }}
                >
                  <SelectTrigger id="recommend-resume" className="w-full">
                    <SelectValue placeholder="Escolha um currículo" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {saved.map((r) => (
                        <SelectItem key={r.id} value={String(r.id)}>
                          {r.title}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
                <FieldDescription>
                  Nada é enviado para as empresas sem a sua escolha.{" "}
                  <button type="button" className="underline underline-offset-2" onClick={() => setCreating(true)}>
                    Cadastrar outro currículo
                  </button>
                </FieldDescription>
              </Field>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field>
                  <FieldLabel htmlFor="recommend-niche">Nicho (opcional)</FieldLabel>
                  <Input id="recommend-niche" placeholder="Ex.: Tecnologia" value={niche} onChange={(e) => setNiche(e.target.value)} />
                </Field>
                <Field>
                  <FieldLabel htmlFor="recommend-work-model">Modelo (opcional)</FieldLabel>
                  <Select
                    items={[{ value: "", label: "Qualquer" }, ...(Object.keys(WORK_MODEL_LABEL) as WorkModel[]).map((value) => ({ value, label: WORK_MODEL_LABEL[value] }))]}
                    value={workModel ?? ""}
                    onValueChange={(value) => setWorkModel(value ? (value as WorkModel) : null)}
                  >
                    <SelectTrigger id="recommend-work-model" className="w-full">
                      <SelectValue placeholder="Qualquer" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        <SelectItem value="">Qualquer</SelectItem>
                        {(Object.keys(WORK_MODEL_LABEL) as WorkModel[]).map((value) => (
                          <SelectItem key={value} value={value}>{WORK_MODEL_LABEL[value]}</SelectItem>
                        ))}
                      </SelectGroup>
                    </SelectContent>
                  </Select>
                </Field>
              </div>
              <Field>
                <FieldLabel htmlFor="recommend-preferences">Preferências (opcional)</FieldLabel>
                <Textarea
                  id="recommend-preferences"
                  rows={3}
                  maxLength={1000}
                  placeholder="Ex.: prefiro trabalhar com dados, em empresa de tecnologia, e não quero vaga de atendimento."
                  value={preferences}
                  onChange={(e) => setPreferences(e.target.value)}
                />
                <FieldDescription>A IA leva isso em conta ao escolher as vagas para você.</FieldDescription>
              </Field>
              <Field>
                <FieldLabel>Local (opcional)</FieldLabel>
                <LocationFilters value={place} onChange={setPlace} />
                <FieldDescription>Filtre por estado, cidade, bairro, rua ou CEP (CEP completo, com 8 dígitos).</FieldDescription>
              </Field>
              <label className="flex cursor-pointer items-start gap-2.5 rounded-lg border p-3 text-sm hover:bg-muted/50">
                <input
                  type="checkbox"
                  className="mt-0.5 size-4 accent-primary"
                  checked={applyToAll}
                  onChange={(e) => setApplyToAll(e.target.checked)}
                />
                <span>
                  <span className="font-medium">Enviar meu currículo para todas as vagas aprovadas</span>
                  <span className="block text-xs text-muted-foreground">
                    Assim que cada vaga for aprovada pela IA, o currículo já é enviado para ela (menos as que você já se
                    candidatou). Se você sair da página no meio, o que já foi enviado continua enviado.
                  </span>
                </span>
              </label>
              <Button type="submit" className="self-start" disabled={busy || selected === null}>
                {busy ? <Spinner data-icon="inline-start" /> : applyToAll ? <UploadIcon data-icon="inline-start" /> : <SparklesIcon data-icon="inline-start" />}
                {applyToAll ? "Achar vagas e enviar" : "Achar vagas"}
              </Button>
            </form>
          )}
        </CardContent>
      </Card>
      )}

      {busy && <SearchProgress progress={progress} noun="vagas" />}

      {!busy && result && result.vacancies.length === 0 && (
        <Empty>
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <FileTextIcon />
            </EmptyMedia>
            <EmptyTitle>Nenhuma vaga para esse currículo</EmptyTitle>
            <EmptyDescription>Não há vagas abertas que combinem com esse currículo agora. Volte mais tarde.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      )}

      {result && result.vacancies.length > 0 && (
        <div className="grid gap-4 md:grid-cols-2">
          {result.vacancies.map((item, index) => (
            <Card key={item.id}>
              <CardHeader>
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <CardTitle className="truncate text-base">{item.name}</CardTitle>
                    {item.company_name && (
                      <CardDescription>
                        <Link to={`/empresas/${item.company_id}`} className="underline-offset-4 hover:underline">
                          {item.company_name}
                        </Link>
                      </CardDescription>
                    )}
                  </div>
                  <span className="shrink-0 rounded-md bg-muted px-1.5 py-0.5 text-xs font-medium tabular-nums text-muted-foreground">
                    #{index + 1}
                  </span>
                </div>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                <ScoreBar score={item.score} />
                <p className="line-clamp-3 text-sm text-muted-foreground">{item.description}</p>
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge item={item} />
                  {item.status === "failed" && item.error && <span className="text-xs text-muted-foreground">{item.error}</span>}
                  <div className="ml-auto flex flex-wrap gap-2">
                    <Button size="sm" variant="outline" onClick={() => setViewing(item)}>
                      <EyeIcon data-icon="inline-start" />
                      Ver vaga
                    </Button>
                    {(item.status === "open" || item.status === "failed") && (
                      <Button size="sm" disabled={applying === item.id} onClick={() => applyTo(item)}>
                        {applying === item.id ? <Spinner data-icon="inline-start" /> : <UploadIcon data-icon="inline-start" />}
                        Candidatar-se
                      </Button>
                    )}
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <Dialog open={viewing !== null} onOpenChange={(open) => !open && setViewing(null)}>
        <DialogContent className="max-h-[92svh] overflow-y-auto sm:max-w-2xl">
          {viewing && (
            <>
              <DialogHeader>
                <DialogTitle className="text-xl">{viewing.name}</DialogTitle>
                <DialogDescription className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  {viewing.company_name && (
                    <Link to={`/empresas/${viewing.company_id}`} className="underline underline-offset-4">
                      {viewing.company_name}
                    </Link>
                  )}
                  <span className="flex items-center gap-1.5">
                    <CalendarIcon className="size-3.5" />
                    Publicada em {formatDate(viewing.created_at)}
                  </span>
                  {viewing.expires_at && <span>Candidaturas até {formatDate(viewing.expires_at)}</span>}
                </DialogDescription>
              </DialogHeader>
              <ScoreBar score={viewing.score} />
              <Section title="Sobre a vaga" text={viewing.description} />
              <Section title="Requisitos" text={viewing.requirements} />
              <Section title="Responsabilidades" text={viewing.responsibilities} />
              {viewing.stages.length > 0 && (
                <div className="flex flex-col gap-1.5">
                  <h4 className="text-sm font-semibold">Etapas do processo</h4>
                  <div className="flex flex-wrap gap-1.5">
                    {viewing.stages.map((stage, i) => (
                      <Badge key={stage} variant="secondary">{i + 1}. {stage}</Badge>
                    ))}
                  </div>
                </div>
              )}
              <DialogFooter className="items-center">
                <StatusBadge item={viewing} />
                {(viewing.status === "open" || viewing.status === "failed") && (
                  <Button
                    disabled={applying === viewing.id}
                    onClick={async () => {
                      await applyTo(viewing)
                      setViewing(null)
                    }}
                  >
                    {applying === viewing.id ? <Spinner data-icon="inline-start" /> : <UploadIcon data-icon="inline-start" />}
                    Candidatar-se com este currículo
                  </Button>
                )}
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  )
}
