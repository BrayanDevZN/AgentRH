import { useEffect, useMemo, useState, type FormEvent } from "react"
import { Link } from "react-router-dom"
import {
  BriefcaseBusinessIcon,
  CalendarIcon,
  ImageIcon,
  MoreHorizontalIcon,
  PencilIcon,
  PlusIcon,
  SearchIcon,
  Trash2Icon,
  UploadIcon,
  MapPinIcon,
  TagIcon,
  UsersIcon,
} from "lucide-react"
import { cn } from "cn"
import { CityPicker } from "@/components/CityPicker"
import { EMPTY_PLACE, LocationFilters, placeActive, plain, type PlaceFilter } from "@/components/LocationFilters"
import { PageHeader } from "@/components/PageHeader"
import { SavedResumeForm } from "@/components/SavedResumeForm"
import { StageEditor } from "@/components/StageEditor"
import { StageProgress } from "@/components/StageProgress"
import { StatusBadge } from "@/components/StatusBadge"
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
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardAction, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { toast } from "@/components/ui/toast"
import { api, errorMessage } from "@/lib/api"
import { useCurrentUser } from "@/lib/auth"
import { endOfDayIso, formatDate, isExpired, toDateInput } from "@/lib/format"
import { DEFAULT_STAGES, STATES, WORK_MODEL_LABEL, type City, type Company, type Resume, type SavedResume, type Vacancy, type WorkModel } from "@/lib/types"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useQuery } from "@/lib/use-query"

const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"]
const PHOTO_MAX = 2 * 1024 * 1024

/** Capa da vaga: a foto, ou um fundo com ícone quando ela não tem (ou não carrega). */
function VacancyCover({ vacancy, version, className }: { vacancy: Vacancy; version: number; className?: string }) {
  const [failed, setFailed] = useState(false)
  return (
    <div className={cn("relative overflow-hidden bg-muted", className)}>
      {vacancy.has_photo && !failed ? (
        <img
          src={api.vacancies.photoUrl(vacancy.id, version)}
          alt=""
          loading="lazy"
          decoding="async"
          onError={() => setFailed(true)}
          className="size-full object-cover transition-transform duration-500 group-hover/vacancy:scale-105"
        />
      ) : (
        <div className="grid size-full place-items-center bg-linear-to-br from-primary/25 via-primary/10 to-muted">
          <BriefcaseBusinessIcon className="size-10 text-foreground/35" />
        </div>
      )}
      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-1/3 bg-linear-to-t from-black/35 to-transparent" />
    </div>
  )
}

/** Texto com várias linhas vira lista (tirando "-", "•" ou "*" do começo); com uma linha só, parágrafo. */
function FormattedText({ text }: { text: string }) {
  const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean)
  if (lines.length <= 1) return <p className="text-sm leading-relaxed whitespace-pre-line">{text}</p>
  return (
    <ul className="flex list-disc flex-col gap-1.5 pl-5 text-sm leading-relaxed marker:text-muted-foreground">
      {lines.map((line, i) => (
        <li key={i}>{line.replace(/^[-•*]\s+/, "")}</li>
      ))}
    </ul>
  )
}

/** Os filtros de local da tela: estado e cidade exatos; bairro e rua por trecho; CEP por início. */
function matchesPlace(v: Vacancy, f: PlaceFilter): boolean {
  if (!placeActive(f)) return true
  const l = v.location
  if (!l) return false
  return (
    (!f.uf || l.state === f.uf) &&
    (!f.city || l.city === f.city.name) &&
    (!f.neighborhood.trim() || plain(l.neighborhood).includes(plain(f.neighborhood))) &&
    (!f.street.trim() || plain(l.street).includes(plain(f.street))) &&
    (!f.zip.trim() || (l.zip_code ?? "").replace(/\D/g, "").startsWith(f.zip.replace(/\D/g, "")))
  )
}

/** Prazo da vaga e, para o admin, quantos candidatos ela já tem. */
function VacancyMeta({ vacancy, isAdmin }: { vacancy: Vacancy; isAdmin: boolean }) {
  const expired = isExpired(vacancy)
  const hasInfo = vacancy.niche || vacancy.work_model || vacancy.location
  if (!hasInfo && !vacancy.expires_at && !(isAdmin && vacancy.applicants !== undefined)) return null
  return (
    <div className="flex flex-wrap gap-1.5">
      {vacancy.niche && (
        <Badge variant="outline">
          <TagIcon data-icon="inline-start" />
          {vacancy.niche}
        </Badge>
      )}
      {(vacancy.work_model || vacancy.location) && (
        <Badge variant="outline">
          <MapPinIcon data-icon="inline-start" />
          {[vacancy.work_model && WORK_MODEL_LABEL[vacancy.work_model], vacancy.location?.label].filter(Boolean).join(" · ")}
        </Badge>
      )}
      {vacancy.expires_at && (
        <Badge variant={expired ? "destructive" : "outline"}>
          <CalendarIcon data-icon="inline-start" />
          {expired ? "Encerrada" : `Até ${formatDate(vacancy.expires_at)}`}
        </Badge>
      )}
      {isAdmin && vacancy.applicants !== undefined && (
        <Badge variant="secondary">
          <UsersIcon data-icon="inline-start" />
          {vacancy.applicants === 1 ? "1 candidato" : `${vacancy.applicants} candidatos`}
        </Badge>
      )}
    </div>
  )
}

function DetailSection({ title, text }: { title: string; text: string }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">{title}</h3>
      <FormattedText text={text} />
    </section>
  )
}

function VacancyDetailsDialog({
  vacancy,
  version,
  resume,
  isAdmin,
  onOpenChange,
  onApply,
}: {
  vacancy: Vacancy | null
  version: number
  resume?: Resume
  isAdmin: boolean
  onOpenChange: (open: boolean) => void
  onApply: (vacancy: Vacancy) => void
}) {
  return (
    <Dialog open={vacancy !== null} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92svh] gap-0 overflow-y-auto p-0 sm:max-w-2xl">
        {vacancy && (
          <div className="group/vacancy flex flex-col">
            <VacancyCover vacancy={vacancy} version={version} className="aspect-[21/9] w-full" />
            <div className="flex flex-col gap-6 p-6">
              <DialogHeader>
                <DialogTitle className="text-xl">{vacancy.name}</DialogTitle>
                <DialogDescription className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <span className="flex items-center gap-1.5">
                    <CalendarIcon className="size-3.5" />
                    Publicada em {formatDate(vacancy.created_at)}
                  </span>
                  {vacancy.company_name && (
                    <Link to={`/empresas/${vacancy.company_id}`} className="underline underline-offset-4">
                      {vacancy.company_name}
                    </Link>
                  )}
                </DialogDescription>
              </DialogHeader>
              <VacancyMeta vacancy={vacancy} isAdmin={isAdmin} />
              <DetailSection title="Sobre a vaga" text={vacancy.description} />
              {vacancy.requirements && <DetailSection title="Requisitos" text={vacancy.requirements} />}
              {vacancy.responsibilities && <DetailSection title="Responsabilidades" text={vacancy.responsibilities} />}
              {resume && (
                <div className="flex flex-col gap-2">
                  <h3 className="text-sm font-medium">Seu andamento</h3>
                  <StageProgress stages={vacancy.stages} resume={resume} />
                </div>
              )}
              <div className="flex items-center justify-end border-t pt-5">
                {resume ? (
                  <StatusBadge status={resume.status} />
                ) : (
                  <Button
                    disabled={isExpired(vacancy)}
                    onClick={() => {
                      onOpenChange(false)
                      onApply(vacancy)
                    }}
                  >
                    <UploadIcon data-icon="inline-start" />
                    {isExpired(vacancy) ? "Vaga encerrada" : "Candidatar-se"}
                  </Button>
                )}
              </div>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}

/** Escolha da foto da vaga, com pré-visualização. */
function PhotoPicker({
  vacancy,
  version,
  file,
  removed,
  onFile,
  onRemoved,
}: {
  vacancy: Vacancy | null
  version: number
  file: File | null
  removed: boolean
  onFile: (file: File | null) => void
  onRemoved: (removed: boolean) => void
}) {
  const [preview, setPreview] = useState<string | null>(null)

  useEffect(() => {
    if (!file) {
      setPreview(null)
      return
    }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  const existing = vacancy?.has_photo && !removed ? api.vacancies.photoUrl(vacancy.id, version) : null
  const shown = preview ?? existing

  function handle(chosen: File | undefined) {
    if (!chosen) return
    if (!PHOTO_TYPES.includes(chosen.type)) {
      toast.add({ title: "Formato não aceito", description: "Use uma imagem JPEG, PNG ou WebP.", type: "error" })
      return
    }
    if (chosen.size > PHOTO_MAX) {
      toast.add({ title: "Imagem grande demais", description: "A foto pode ter no máximo 2 MB.", type: "error" })
      return
    }
    onRemoved(false)
    onFile(chosen)
  }

  return (
    <Field>
      <FieldLabel htmlFor="vacancy-photo">Foto da vaga (opcional)</FieldLabel>
      <div className="w-full max-w-sm overflow-hidden rounded-lg border border-dashed bg-muted/40">
        {shown ? (
          <img src={shown} alt="Pré-visualização da foto da vaga" className="aspect-[16/9] w-full object-cover" />
        ) : (
          <div className="flex aspect-[16/9] flex-col items-center justify-center gap-2 text-muted-foreground">
            <ImageIcon className="size-8" />
            <span className="text-xs">JPEG, PNG ou WebP, até 2 MB</span>
          </div>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Input
          id="vacancy-photo"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="max-w-xs"
          onChange={(e) => {
            handle(e.target.files?.[0])
            e.target.value = ""
          }}
        />
        {shown && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => {
              onFile(null)
              if (vacancy?.has_photo) onRemoved(true)
            }}
          >
            Remover foto
          </Button>
        )}
      </div>
    </Field>
  )
}

function VacancyFormDialog({
  vacancy,
  companies,
  version,
  open,
  onOpenChange,
  onSaved,
}: {
  vacancy: Vacancy | null
  companies: Company[]
  version: number
  open: boolean
  onOpenChange: (open: boolean) => void
  onSaved: () => void
}) {
  const [companyId, setCompanyId] = useState<number | null>(null)
  const [name, setName] = useState("")
  const [description, setDescription] = useState("")
  const [requirements, setRequirements] = useState("")
  const [responsibilities, setResponsibilities] = useState("")
  const [preferences, setPreferences] = useState("")
  const [niche, setNiche] = useState("")
  const [workModel, setWorkModel] = useState<WorkModel | "">("presencial")
  const [uf, setUf] = useState("")
  const [place, setPlace] = useState<City | null>(null)
  const [neighborhood, setNeighborhood] = useState("")
  const [street, setStreet] = useState("")
  const [streetNumber, setStreetNumber] = useState("")
  const [zip, setZip] = useState("")
  const [complement, setComplement] = useState("")
  const [stages, setStages] = useState<string[]>(DEFAULT_STAGES)
  const [expires, setExpires] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [removed, setRemoved] = useState(false)
  const [busy, setBusy] = useState(false)
  const [lastOpen, setLastOpen] = useState(false)

  // Preenche o formulário toda vez que o diálogo abre.
  if (open !== lastOpen) {
    setLastOpen(open)
    if (open) {
      setCompanyId(vacancy?.company_id ?? (companies.length === 1 ? companies[0].id : null))
      setName(vacancy?.name ?? "")
      setDescription(vacancy?.description ?? "")
      setRequirements(vacancy?.requirements ?? "")
      setResponsibilities(vacancy?.responsibilities ?? "")
      setPreferences(vacancy?.preferences ?? "")
      setNiche(vacancy?.niche ?? "")
      setWorkModel(vacancy ? (vacancy.work_model ?? "") : "presencial")
      const saved = vacancy?.location
      setUf(saved?.state ?? "")
      setPlace(saved ? { id: 0, name: saved.city, state: saved.state, label: saved.label } : null)
      setNeighborhood(saved?.neighborhood ?? "")
      setStreet(saved?.street ?? "")
      setStreetNumber(saved?.number ?? "")
      setZip(saved?.zip_code ?? "")
      setComplement(saved?.complement ?? "")
      setStages(vacancy?.stages ?? DEFAULT_STAGES)
      setExpires(toDateInput(vacancy?.expires_at))
      setFile(null)
      setRemoved(false)
    }
  }

  // CEP completo: confere no ViaCEP e preenche estado, cidade, rua e bairro (o que já estiver escrito é trocado).
  async function handleZip(value: string) {
    setZip(value)
    if (value.replace(/\D/g, "").length !== 8) return
    try {
      const found = await api.locations.zip(value)
      setZip(found.zip_code)
      setUf(found.state)
      setPlace({ id: found.ibge_id ?? 0, name: found.city, state: found.state, label: `${found.city}, ${found.state}` })
      if (found.street) setStreet(found.street)
      if (found.neighborhood) setNeighborhood(found.neighborhood)
    } catch (error) {
      toast.add({ title: "CEP", description: errorMessage(error), type: "error" })
    }
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    try {
      // O prazo só vai quando mudou (editar uma vaga vencida sem mexer na data não pode falhar): vazio remove.
      const original = toDateInput(vacancy?.expires_at)
      const expiresAt = expires === original ? undefined : expires ? endOfDayIso(expires) : ""
      const location =
        workModel !== "remoto" && uf && place
          ? { state: place.state, city: place.name, neighborhood, street, number: streetNumber, zipCode: zip, complement }
          : undefined // remota: o servidor remove o local que existia
      const data = { name, description, requirements, responsibilities, preferences, niche, workModel, location, stages, expiresAt } // vazio em requisitos/responsabilidades/preferências apaga
      if ((workModel === "presencial" || workModel === "hibrido") && !(uf && place)) {
        toast.add({ title: "Informe o estado e a cidade", description: "Vagas presenciais ou híbridas precisam dos dois (escolha a cidade na lista).", type: "error" })
        return
      }
      if (!vacancy && companyId === null) {
        toast.add({ title: "Escolha a empresa", description: "Toda vaga pertence a uma empresa.", type: "error" })
        return
      }
      const saved = vacancy
        ? await api.vacancies.update(vacancy.id, data)
        : await api.vacancies.create({ ...data, companyId: companyId ?? undefined })
      let photoProblem: string | null = null
      try {
        if (file) await api.vacancies.uploadPhoto(saved.id, file)
        else if (removed && vacancy?.has_photo) await api.vacancies.removePhoto(saved.id)
      } catch (error) {
        photoProblem = errorMessage(error)
      }
      if (photoProblem) {
        toast.add({ title: "Vaga salva, mas a foto não foi enviada", description: photoProblem, type: "error" })
      } else {
        toast.add({ title: vacancy ? "Vaga atualizada" : "Vaga publicada", type: "success" })
      }
      onOpenChange(false)
      onSaved()
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92svh] overflow-y-auto sm:max-w-xl">
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <DialogHeader>
            <DialogTitle>{vacancy ? "Editar vaga" : "Nova vaga"}</DialogTitle>
            <DialogDescription>
              Só a descrição é obrigatória. A IA usa tudo o que você preencher para avaliar os currículos.
            </DialogDescription>
          </DialogHeader>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="vacancy-company">Empresa *</FieldLabel>
              {vacancy ? (
                <p id="vacancy-company" className="text-sm text-muted-foreground">{vacancy.company_name ?? "Sem empresa"}</p>
              ) : (
                <Select
                  items={companies.map((c) => ({ value: String(c.id), label: c.name }))}
                  value={companyId === null ? null : String(companyId)}
                  onValueChange={(value) => setCompanyId(value ? Number(value) : null)}
                >
                  <SelectTrigger id="vacancy-company" className="w-full">
                    <SelectValue placeholder="Selecione a empresa" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {companies.map((c) => (
                        <SelectItem key={c.id} value={String(c.id)}>{c.name}</SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              )}
            </Field>
            <Field>
              <FieldLabel htmlFor="vacancy-name">Nome *</FieldLabel>
              <Input id="vacancy-name" required value={name} onChange={(e) => setName(e.target.value)} />
            </Field>
            <Field>
              <FieldLabel htmlFor="vacancy-niche">Nicho (opcional)</FieldLabel>
              <Input
                id="vacancy-niche"
                maxLength={80}
                placeholder={companies.find((c) => c.id === (vacancy?.company_id ?? companyId))?.niche ?? "Ex.: Tecnologia"}
                value={niche}
                onChange={(e) => setNiche(e.target.value)}
              />
              <FieldDescription>Vazio: vale o nicho da empresa.</FieldDescription>
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="vacancy-work-model">Modelo de trabalho *</FieldLabel>
                <Select
                  items={(Object.keys(WORK_MODEL_LABEL) as WorkModel[]).map((value) => ({ value, label: WORK_MODEL_LABEL[value] }))}
                  value={workModel || null}
                  onValueChange={(value) => setWorkModel((value as WorkModel | null) ?? "")}
                >
                  <SelectTrigger id="vacancy-work-model" className="w-full">
                    <SelectValue placeholder="Selecione" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {(Object.keys(WORK_MODEL_LABEL) as WorkModel[]).map((value) => (
                        <SelectItem key={value} value={value}>{WORK_MODEL_LABEL[value]}</SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
            </div>
            {workModel !== "remoto" && (
              <div className="grid gap-4 sm:grid-cols-6">
                <Field className="sm:col-span-2">
                  <FieldLabel htmlFor="vacancy-state">Estado *</FieldLabel>
                  <Select
                    items={STATES.map((s) => ({ value: s, label: s }))}
                    value={uf || null}
                    onValueChange={(value) => {
                      setUf(value ?? "")
                      if (place && place.state !== value) setPlace(null)
                    }}
                  >
                    <SelectTrigger id="vacancy-state" className="w-full">
                      <SelectValue placeholder="UF" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        {STATES.map((s) => (
                          <SelectItem key={s} value={s}>{s}</SelectItem>
                        ))}
                      </SelectGroup>
                    </SelectContent>
                  </Select>
                </Field>
                <Field className="sm:col-span-4">
                  <FieldLabel htmlFor="vacancy-city">Cidade *</FieldLabel>
                  <CityPicker
                    id="vacancy-city"
                    state={uf}
                    disabled={!uf}
                    placeholder={uf ? "Digite e escolha a cidade" : "Escolha o estado primeiro"}
                    value={place}
                    onChange={setPlace}
                  />
                </Field>
                <Field className="sm:col-span-2">
                  <FieldLabel htmlFor="vacancy-zip">CEP</FieldLabel>
                  <Input id="vacancy-zip" inputMode="numeric" maxLength={9} placeholder="00000-000" value={zip} onChange={(e) => void handleZip(e.target.value)} />
                </Field>
                <Field className="sm:col-span-3">
                  <FieldLabel htmlFor="vacancy-street">Rua</FieldLabel>
                  <Input id="vacancy-street" maxLength={160} value={street} onChange={(e) => setStreet(e.target.value)} />
                </Field>
                <Field className="sm:col-span-1">
                  <FieldLabel htmlFor="vacancy-number">Nº</FieldLabel>
                  <Input id="vacancy-number" maxLength={20} value={streetNumber} onChange={(e) => setStreetNumber(e.target.value)} />
                </Field>
                <Field className="sm:col-span-3">
                  <FieldLabel htmlFor="vacancy-neighborhood">Bairro</FieldLabel>
                  <Input id="vacancy-neighborhood" maxLength={120} value={neighborhood} onChange={(e) => setNeighborhood(e.target.value)} />
                </Field>
                <Field className="sm:col-span-3">
                  <FieldLabel htmlFor="vacancy-complement">Complemento</FieldLabel>
                  <Input id="vacancy-complement" maxLength={120} value={complement} onChange={(e) => setComplement(e.target.value)} />
                </Field>
              </div>
            )}
            <PhotoPicker
              vacancy={vacancy}
              version={version}
              file={file}
              removed={removed}
              onFile={setFile}
              onRemoved={setRemoved}
            />
            <Field>
              <FieldLabel htmlFor="vacancy-description">Descrição *</FieldLabel>
              <Textarea
                id="vacancy-description"
                rows={4}
                required
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
              <FieldDescription>Apresente a vaga e a área em poucas linhas.</FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="vacancy-requirements">Requisitos (opcional)</FieldLabel>
              <Textarea
                id="vacancy-requirements"
                rows={4}
                value={requirements}
                onChange={(e) => setRequirements(e.target.value)}
              />
              <FieldDescription>Um por linha: o que a pessoa precisa ter ou saber.</FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="vacancy-responsibilities">Responsabilidades (opcional)</FieldLabel>
              <Textarea
                id="vacancy-responsibilities"
                rows={4}
                value={responsibilities}
                onChange={(e) => setResponsibilities(e.target.value)}
              />
              <FieldDescription>Uma por linha: o que a pessoa vai fazer no dia a dia.</FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="vacancy-preferences">Preferências da vaga (opcional)</FieldLabel>
              <Textarea
                id="vacancy-preferences"
                rows={3}
                value={preferences}
                onChange={(e) => setPreferences(e.target.value)}
              />
              <FieldDescription>
                O que você prefere ver nos currículos. Só a equipe da empresa vê este campo; a IA leva em conta ao analisar as candidaturas, sem mostrá-lo aos candidatos.
              </FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="vacancy-expires">Expiração (opcional)</FieldLabel>
              <Input
                id="vacancy-expires"
                type="date"
                value={expires}
                min={vacancy ? undefined : toDateInput(new Date().toISOString())}
                onChange={(e) => setExpires(e.target.value)}
              />
              <FieldDescription>
                Até esse dia (inclusive) a vaga recebe candidaturas. Em branco, ela fica aberta até você excluí-la.
              </FieldDescription>
            </Field>
            <Field>
              <FieldLabel>Etapas do processo</FieldLabel>
              <StageEditor stages={stages} onChange={setStages} />
              <FieldDescription>
                Só a Triagem (análise do currículo) é obrigatória. O candidato é avisado por e-mail a cada etapa.
              </FieldDescription>
            </Field>
          </FieldGroup>
          <DialogFooter>
            <Button type="submit" disabled={busy}>
              {busy && <Spinner data-icon="inline-start" />}
              {vacancy ? "Salvar" : "Publicar vaga"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function ApplyDialog({
  vacancy,
  onOpenChange,
  onApplied,
}: {
  vacancy: Vacancy | null
  onOpenChange: (open: boolean) => void
  onApplied: () => void
}) {
  const [saved, setSaved] = useState<SavedResume[] | null>(null)
  const [selected, setSelected] = useState<number | null>(null)
  const [creating, setCreating] = useState(false)
  const [busy, setBusy] = useState(false)

  // Ao abrir, carrega os currículos salvos. Sem nenhum, já abre o cadastro de um novo.
  useEffect(() => {
    if (!vacancy) return
    let active = true
    setSaved(null)
    setSelected(null)
    setCreating(false)
    api.savedResumes
      .list()
      .then((list) => {
        if (!active) return
        setSaved(list)
        setSelected(list[0]?.id ?? null)
        setCreating(list.length === 0)
      })
      .catch((error) => {
        if (active) toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
      })
    return () => {
      active = false
    }
  }, [vacancy])

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!vacancy || selected === null) return
    setBusy(true)
    try {
      await api.resumes.create(vacancy.id, selected)
      toast.add({
        title: "Candidatura enviada",
        description: "A IA está analisando. O resultado chega por e-mail e em Minhas candidaturas.",
        type: "success",
      })
      onOpenChange(false)
      onApplied()
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={vacancy !== null} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Candidatar-se</DialogTitle>
          <DialogDescription>{vacancy?.name}</DialogDescription>
        </DialogHeader>
        {saved === null ? (
          <Skeleton className="h-24 rounded-lg" />
        ) : creating ? (
          <div className="flex flex-col gap-3">
            <p className="text-sm text-muted-foreground">
              {saved.length === 0
                ? "Você ainda não tem currículos salvos. Cadastre o primeiro para se candidatar."
                : "Cadastre um novo currículo."}
            </p>
            <SavedResumeForm
              onSaved={(created) => {
                setSaved([created, ...saved])
                setSelected(created.id)
                setCreating(false)
              }}
              onCancel={saved.length > 0 ? () => setCreating(false) : undefined}
            />
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <Field>
              <FieldLabel htmlFor="apply-resume">Currículo</FieldLabel>
              <Select
                items={saved.map((r) => ({ value: String(r.id), label: r.title }))}
                value={selected === null ? null : String(selected)}
                onValueChange={(value) => setSelected(value ? Number(value) : null)}
              >
                <SelectTrigger id="apply-resume" className="w-full">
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
                Você pode se candidatar uma vez por vaga.{" "}
                <button type="button" className="underline underline-offset-2" onClick={() => setCreating(true)}>
                  Cadastrar outro currículo
                </button>
              </FieldDescription>
            </Field>
            <DialogFooter>
              <Button type="submit" disabled={busy || selected === null}>
                {busy ? <Spinner data-icon="inline-start" /> : <UploadIcon data-icon="inline-start" />}
                Enviar candidatura
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}

export default function Vacancies() {
  const user = useCurrentUser()
  const isAdmin = user.role === "admin"
  const [search, setSearch] = useState("")
  const [nicheFilter, setNicheFilter] = useState("")
  const [modelFilter, setModelFilter] = useState<WorkModel | null>(null)
  const [placeFilter, setPlaceFilter] = useState<PlaceFilter>(EMPTY_PLACE)
  const [filtersKey, setFiltersKey] = useState(0) // remonta o campo de cidade ao limpar os filtros
  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<Vacancy | null>(null)
  const [applying, setApplying] = useState<Vacancy | null>(null)
  const [viewing, setViewing] = useState<Vacancy | null>(null)
  const [deleting, setDeleting] = useState<Vacancy | null>(null)
  const [photoVersion, setPhotoVersion] = useState(() => Date.now()) // muda a cada edição: busca a foto de novo

  const { data, reload } = useQuery(async () => {
    // Quem pode publicar: o admin em qualquer empresa; os demais, nas empresas em que têm a permissão de vagas.
    const [vacancies, resumes, mine, everything] = await Promise.all([
      api.vacancies.list(),
      api.resumes.listMine(),
      api.companies.mine(),
      isAdmin ? api.companies.search() : Promise.resolve([] as Company[]),
    ])
    const manageable = isAdmin ? everything : mine.filter((c) => c.my_permissions?.includes("vacancies"))
    return { vacancies, resumes, manageable }
  })

  const manageable = data?.manageable ?? []
  const canManage = (vacancy: Vacancy) =>
    isAdmin || (vacancy.company_id !== undefined && manageable.some((c) => c.id === vacancy.company_id))

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase()
    const niche = nicheFilter.trim().toLowerCase()
    return (data?.vacancies ?? []).filter(
      (v) =>
        (!term ||
          [v.name, v.description, v.requirements, v.responsibilities].some((text) => text?.toLowerCase().includes(term))) &&
        (!niche || v.niche?.toLowerCase().includes(niche)) &&
        (!modelFilter || v.work_model === modelFilter) &&
        matchesPlace(v, placeFilter),
    )
  }, [data, search, nicheFilter, modelFilter, placeFilter])
  const filtering = Boolean(search.trim() || nicheFilter.trim() || modelFilter || placeActive(placeFilter))

  const myResume = (vacancyId: number) => data?.resumes.find((r) => r.vacancy_id === vacancyId)

  function openCreate() {
    setEditing(null)
    setFormOpen(true)
  }

  function openEdit(vacancy: Vacancy) {
    setEditing(vacancy)
    setFormOpen(true)
  }

  async function confirmDelete() {
    if (!deleting) return
    try {
      await api.vacancies.remove(deleting.id)
      toast.add({ title: "Vaga excluída", type: "success" })
      setDeleting(null)
      reload()
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    }
  }

  return (
    <>
      <PageHeader
        title="Vagas"
        description={manageable.length > 0 ? "Publique e gerencie as vagas das suas empresas." : "Encontre uma vaga e envie seu currículo."}
        actions={
          data &&
          (manageable.length > 0 ? (
            <Button onClick={openCreate}>
              <PlusIcon data-icon="inline-start" />
              Nova vaga
            </Button>
          ) : (
            <Button variant="outline" render={<Link to="/empresas" />}>
              <PlusIcon data-icon="inline-start" />
              Cadastre uma empresa para publicar vagas
            </Button>
          ))
        }
      />

      <div className="flex flex-wrap items-center gap-2">
        <InputGroup className="w-full sm:max-w-xs">
          <InputGroupInput placeholder="Buscar vagas" value={search} onChange={(e) => setSearch(e.target.value)} />
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
        </InputGroup>
        <Input className="w-full sm:w-40" placeholder="Nicho" aria-label="Filtrar por nicho" value={nicheFilter} onChange={(e) => setNicheFilter(e.target.value)} />
        <Select
          items={[{ value: "", label: "Qualquer modelo" }, ...(Object.keys(WORK_MODEL_LABEL) as WorkModel[]).map((value) => ({ value, label: WORK_MODEL_LABEL[value] }))]}
          value={modelFilter ?? ""}
          onValueChange={(value) => setModelFilter(value ? (value as WorkModel) : null)}
        >
          <SelectTrigger className="w-full sm:w-44" aria-label="Filtrar por modelo de trabalho">
            <SelectValue placeholder="Qualquer modelo" />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="">Qualquer modelo</SelectItem>
              {(Object.keys(WORK_MODEL_LABEL) as WorkModel[]).map((value) => (
                <SelectItem key={value} value={value}>{WORK_MODEL_LABEL[value]}</SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
        <LocationFilters value={placeFilter} onChange={setPlaceFilter} resetKey={filtersKey} />
        {filtering && (
          <Button
            variant="ghost"
            onClick={() => {
              setSearch("")
              setNicheFilter("")
              setModelFilter(null)
              setPlaceFilter(EMPTY_PLACE)
              setFiltersKey((k) => k + 1)
            }}
          >
            Limpar filtros
          </Button>
        )}
      </div>

      {!data ? (
        <div className="mt-2 grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-80" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <Empty className="mt-2 border">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <BriefcaseBusinessIcon />
            </EmptyMedia>
            <EmptyTitle>Nenhuma vaga encontrada</EmptyTitle>
            <EmptyDescription>
              {filtering ? "Tente outros filtros ou termos de busca." : "Ainda não há vagas publicadas."}
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <div className="mt-2 grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {filtered.map((vacancy) => {
            const resume = myResume(vacancy.id)
            return (
              <Card
                key={vacancy.id}
                className="group/vacancy pt-0 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-xl hover:ring-foreground/20"
              >
                <button
                  type="button"
                  onClick={() => setViewing(vacancy)}
                  className="block w-full cursor-pointer text-left outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  aria-label={`Ver detalhes de ${vacancy.name}`}
                >
                  <VacancyCover vacancy={vacancy} version={photoVersion} className="aspect-[16/9] w-full" />
                </button>
                <CardHeader>
                  <CardTitle className="line-clamp-2 text-base">{vacancy.name}</CardTitle>
                  <CardDescription className="flex items-center gap-1.5">
                    <CalendarIcon className="size-3.5" />
                    Publicada em {formatDate(vacancy.created_at)}
                  </CardDescription>
                  {vacancy.company_name && (
                    <Link
                      to={`/empresas/${vacancy.company_id}`}
                      className="text-xs font-medium text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
                    >
                      {vacancy.company_name}
                    </Link>
                  )}
                  {canManage(vacancy) && (
                    <CardAction>
                      <DropdownMenu>
                        <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" />}>
                          <MoreHorizontalIcon />
                          <span className="sr-only">Ações da vaga</span>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuGroup>
                            <DropdownMenuItem onClick={() => openEdit(vacancy)}>
                              <PencilIcon />
                              Editar
                            </DropdownMenuItem>
                            <DropdownMenuItem variant="destructive" onClick={() => setDeleting(vacancy)}>
                              <Trash2Icon />
                              Excluir
                            </DropdownMenuItem>
                          </DropdownMenuGroup>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </CardAction>
                  )}
                </CardHeader>
                <CardContent className="flex flex-1 flex-col gap-3">
                  <p className="line-clamp-3 text-sm text-muted-foreground">{vacancy.description}</p>
                  <VacancyMeta vacancy={vacancy} isAdmin={canManage(vacancy)} />
                  {(vacancy.requirements || vacancy.responsibilities) && (
                    <div className="flex flex-wrap gap-1.5">
                      {vacancy.requirements && <Badge variant="secondary">Requisitos</Badge>}
                      {vacancy.responsibilities && <Badge variant="secondary">Responsabilidades</Badge>}
                    </div>
                  )}
                </CardContent>
                <CardFooter className="gap-2">
                  <Button variant="ghost" onClick={() => setViewing(vacancy)}>
                    Ver detalhes
                  </Button>
                  {resume ? (
                    <span className="ml-auto">
                      <StatusBadge status={resume.status} />
                    </span>
                  ) : (
                    <Button
                      variant="outline"
                      className="ml-auto"
                      disabled={isExpired(vacancy)}
                      onClick={() => setApplying(vacancy)}
                    >
                      <UploadIcon data-icon="inline-start" />
                      {isExpired(vacancy) ? "Vaga encerrada" : "Candidatar-se"}
                    </Button>
                  )}
                </CardFooter>
              </Card>
            )
          })}
        </div>
      )}

      <VacancyFormDialog
        vacancy={editing}
        companies={manageable}
        version={photoVersion}
        open={formOpen}
        onOpenChange={setFormOpen}
        onSaved={() => {
          setPhotoVersion(Date.now())
          reload()
        }}
      />
      <VacancyDetailsDialog
        vacancy={viewing}
        version={photoVersion}
        resume={viewing ? myResume(viewing.id) : undefined}
        isAdmin={viewing ? canManage(viewing) : false}
        onOpenChange={(open) => !open && setViewing(null)}
        onApply={setApplying}
      />
      <ApplyDialog vacancy={applying} onOpenChange={(open) => !open && setApplying(null)} onApplied={reload} />

      <AlertDialog open={deleting !== null} onOpenChange={(open) => !open && setDeleting(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Excluir {deleting?.name}?</AlertDialogTitle>
            <AlertDialogDescription>
              As candidaturas dessa vaga também serão apagadas. Essa ação não pode ser desfeita.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancelar</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={confirmDelete}>
              Excluir
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
