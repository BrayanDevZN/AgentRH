import { useEffect, useMemo, useRef, useState } from "react"
import { EyeIcon, MailPlusIcon, SearchIcon, UsersIcon } from "lucide-react"
import { CandidateViewDialog } from "@/components/CandidateViewDialog"
import { PageHeader } from "@/components/PageHeader"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Field, FieldLabel } from "@/components/ui/field"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Spinner } from "@/components/ui/spinner"
import { toast } from "@/components/ui/toast"
import { api, errorMessage } from "@/lib/api"
import { useCurrentUser } from "@/lib/auth"
import { INVITE_LABEL, type Candidate, type Company } from "@/lib/types"
import { useQuery } from "@/lib/use-query"

export default function SearchCandidates() {
  const user = useCurrentUser()
  const isAdmin = user.role === "admin"
  const [companyId, setCompanyId] = useState<number | null>(null)
  const [vacancyId, setVacancyId] = useState<number | null>(null)
  const [results, setResults] = useState<Candidate[] | null>(null)
  const [searching, setSearching] = useState(false)
  const [inviting, setInviting] = useState<number | null>(null)
  const [viewing, setViewing] = useState<number | null>(null)
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null)
  const running = useRef<AbortController | null>(null)

  // Sair da página cancela a busca: a API para de chamar a IA.
  useEffect(() => () => running.current?.abort(), [])

  const { data } = useQuery(async () => {
    // Quem busca: o admin em qualquer empresa; os demais, nas empresas em que têm a permissão de candidaturas.
    const [mine, everything, vacancies] = await Promise.all([
      api.companies.mine(),
      isAdmin ? api.companies.search() : Promise.resolve([] as Company[]),
      api.vacancies.list(),
    ])
    const companies = isAdmin ? everything : mine.filter((c) => c.my_permissions?.includes("resumes"))
    return { companies, vacancies }
  })

  const vacancies = useMemo(
    () => (data?.vacancies ?? []).filter((v) => v.company_id === companyId),
    [data, companyId],
  )

  async function search() {
    if (vacancyId === null) return
    running.current?.abort()
    const controller = new AbortController()
    running.current = controller
    setSearching(true)
    setProgress(null)
    setResults([])
    try {
      await api.candidates.search(
        vacancyId,
        (update) => {
          if (controller.signal.aborted) return
          if (update.type === "progress") setProgress({ done: update.done, total: update.total })
          if (update.type === "results") {
            setProgress({ done: update.done, total: update.total })
            setResults((list) => [...(list ?? []), ...update.candidates]) // os lotes já chegam na ordem do reranking
          }
          if (update.type === "done" && update.unevaluated > 0) {
            toast.add({ title: `${update.unevaluated} currículo(s) não puderam ser avaliados`, description: "Busque de novo em instantes.", type: "error" })
          }
        },
        controller.signal,
      )
    } catch (error) {
      if (!controller.signal.aborted) toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    } finally {
      if (running.current === controller) {
        setSearching(false)
        setProgress(null)
      }
    }
  }

  /** Trocar de empresa ou de vaga descarta a busca em andamento e o resultado dela. */
  function reset() {
    running.current?.abort()
    running.current = null
    setSearching(false)
    setProgress(null)
    setResults(null)
  }

  async function invite(candidate: Candidate) {
    if (vacancyId === null) return
    setInviting(candidate.saved_resume_id)
    try {
      await api.vacancyInvitations.create(vacancyId, candidate.saved_resume_id)
      toast.add({ title: "Convite enviado", description: `${candidate.candidate_name ?? "O candidato"} foi avisado.`, type: "success" })
      setResults((list) =>
        list?.map((c) => (c.saved_resume_id === candidate.saved_resume_id ? { ...c, invite_status: "pending" } : c)) ?? null,
      )
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    } finally {
      setInviting(null)
    }
  }

  const companies = data?.companies ?? []

  return (
    <>
      <PageHeader
        title="Buscar candidatos"
        description="Escolha a empresa e a vaga: o sistema procura os currículos salvos mais parecidos, e a IA mostra os que servem para a vaga."
      />

      <Card className="grid gap-4 p-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
        <Field>
          <FieldLabel htmlFor="search-company">Empresa</FieldLabel>
          <Select
            items={companies.map((c) => ({ value: String(c.id), label: c.name }))}
            value={companyId === null ? null : String(companyId)}
            onValueChange={(value) => {
              setCompanyId(value ? Number(value) : null)
              setVacancyId(null)
              reset()
            }}
          >
            <SelectTrigger id="search-company" className="w-full">
              <SelectValue placeholder={data ? "Selecione a empresa" : "Carregando..."} />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                {companies.map((c) => (
                  <SelectItem key={c.id} value={String(c.id)}>
                    {c.name}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </Field>
        <Field>
          <FieldLabel htmlFor="search-vacancy">Vaga</FieldLabel>
          <Select
            items={vacancies.map((v) => ({ value: String(v.id), label: v.name }))}
            value={vacancyId === null ? null : String(vacancyId)}
            onValueChange={(value) => {
              setVacancyId(value ? Number(value) : null)
              reset()
            }}
            disabled={companyId === null}
          >
            <SelectTrigger id="search-vacancy" className="w-full">
              <SelectValue placeholder={companyId === null ? "Escolha a empresa primeiro" : "Selecione a vaga"} />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                {vacancies.map((v) => (
                  <SelectItem key={v.id} value={String(v.id)}>
                    {v.name}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </Field>
        <Button onClick={search} disabled={vacancyId === null || searching}>
          {searching ? <Spinner data-icon="inline-start" /> : <SearchIcon data-icon="inline-start" />}
          Buscar candidatos
        </Button>
      </Card>

      {companies.length === 0 && data && (
        <Empty className="border">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <UsersIcon />
            </EmptyMedia>
            <EmptyTitle>Nenhuma empresa disponível</EmptyTitle>
            <EmptyDescription>Você precisa da permissão de candidaturas em uma empresa para buscar candidatos.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      )}

      {searching && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
          <Spinner />
          {progress && progress.total > 0
            ? `A IA está conferindo os currículos: ${progress.done} de ${progress.total}`
            : "Procurando currículos parecidos..."}
        </p>
      )}

      {!searching && results !== null && results.length === 0 && (
        <Empty className="border">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <UsersIcon />
            </EmptyMedia>
            <EmptyTitle>Nenhum candidato encontrado</EmptyTitle>
            <EmptyDescription>Ainda não há currículos salvos que combinem com essa vaga.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      )}

      {results !== null && results.length > 0 && (
        <div className="grid gap-3">
          {results.map((c) => (
            <Card key={c.saved_resume_id} className="flex-row flex-wrap items-center gap-3 p-4">
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{c.candidate_name ?? "Candidato"}</p>
                <p className="truncate text-sm text-muted-foreground">{c.title}</p>
              </div>
              <Badge variant="secondary" title="Similaridade com a vaga">
                {Math.round(c.score * 100)}% de afinidade
              </Badge>
              {c.invite_status && <Badge variant={c.invite_status === "declined" ? "destructive" : "default"}>{INVITE_LABEL[c.invite_status]}</Badge>}
              <Button variant="outline" size="sm" onClick={() => setViewing(c.saved_resume_id)}>
                <EyeIcon data-icon="inline-start" />
                Ver
              </Button>
              <Button
                size="sm"
                disabled={c.invite_status !== undefined || inviting === c.saved_resume_id}
                onClick={() => invite(c)}
              >
                {inviting === c.saved_resume_id ? <Spinner data-icon="inline-start" /> : <MailPlusIcon data-icon="inline-start" />}
                Convidar
              </Button>
            </Card>
          ))}
        </div>
      )}

      <CandidateViewDialog id={viewing} onClose={() => setViewing(null)} />
    </>
  )
}
