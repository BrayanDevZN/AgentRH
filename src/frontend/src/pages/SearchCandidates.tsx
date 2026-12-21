import { useEffect, useMemo, useRef, useState } from "react"
import { EyeIcon, MailPlusIcon, SearchIcon, UsersIcon } from "lucide-react"
import { CandidateViewDialog } from "@/components/CandidateViewDialog"
import { PageHeader } from "@/components/PageHeader"
import { SearchHistoryList } from "@/components/SearchHistoryList"
import { SearchProgress } from "@/components/SearchProgress"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { toast } from "@/components/ui/toast"
import { api, errorMessage } from "@/lib/api"
import { useCurrentUser } from "@/lib/auth"
import { INVITE_LABEL, type Candidate, type Company, type SavedSearch } from "@/lib/types"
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
  const [history, setHistory] = useState<SavedSearch[]>([])
  const [listing, setListing] = useState(true) // começa no histórico; sem nenhuma busca, vai direto para o formulário
  const [viewingVacancy, setViewingVacancy] = useState<number | null>(null)
  const [considerations, setConsiderations] = useState("") // opcional: o que a pessoa prefere ver nos currículos

  function loadHistory() {
    return api.candidates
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
      await api.candidates.deleteSearch(item.id)
      toast.add({ title: "Busca excluída", type: "success" })
      await loadHistory()
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    }
  }

  async function openSearch(item: SavedSearch) {
    reset()
    setListing(false)
    setCompanyId(item.company_id ?? null)
    setVacancyId(item.source_id)
    try {
      setResults(await api.candidates.saved(item.id))
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    }
  }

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

  async function search(refresh: boolean) {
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
        refresh,
        (update) => {
          if (controller.signal.aborted) return
          if (update.type === "existing") {
            toast.add({ title: "Você já fez essa busca", description: "A busca existente vai ser atualizada." })
          }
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
        considerations,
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
  const shownVacancy = data?.vacancies.find((v) => v.id === viewingVacancy)

  return (
    <>
      <PageHeader
        title="Buscar candidatos"
        description="Escolha a empresa e a vaga: o sistema procura os currículos salvos mais parecidos, e a IA mostra os que servem para a vaga."
      />

      {listing && (
        <SearchHistoryList
          searches={history}
          noun="currículo"
          viewLabel="Ver vaga"
          onOpen={openSearch}
          onDelete={deleteSearch}
          onView={(s) => setViewingVacancy(s.source_id)}
          onNew={() => {
            reset()
            setListing(false)
          }}
        />
      )}

      {!listing && (history.length > 0 || results !== null) && (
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
          {results !== null && vacancyId !== null && (
            <>
              <Button variant="outline" size="sm" disabled={searching} onClick={() => search(true)}>
                Atualizar busca
              </Button>
              <Button variant="outline" size="sm" onClick={() => setViewingVacancy(vacancyId)}>
                <EyeIcon data-icon="inline-start" />
                Ver vaga
              </Button>
            </>
          )}
        </div>
      )}

      {!listing && (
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
        <Button onClick={() => search(false)} disabled={vacancyId === null || searching}>
          {searching ? <Spinner data-icon="inline-start" /> : <SearchIcon data-icon="inline-start" />}
          Buscar candidatos
        </Button>
        <Field className="sm:col-span-3">
          <FieldLabel htmlFor="search-considerations">Considerações (opcional)</FieldLabel>
          <Textarea
            id="search-considerations"
            rows={2}
            maxLength={500}
            placeholder="Ex.: prefiro quem já trabalhou com APIs em Python e tem experiência em equipes pequenas"
            value={considerations}
            onChange={(e) => setConsiderations(e.target.value)}
          />
          <FieldDescription>
            O que você gostaria de ver no currículo. A IA leva isso em conta ao avaliar. Vale também para &quot;Atualizar busca&quot;.
          </FieldDescription>
        </Field>
      </Card>
      )}

      {!listing && companies.length === 0 && data && (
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

      {searching && <SearchProgress progress={progress} noun="currículos" />}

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

      <Dialog open={viewingVacancy !== null} onOpenChange={(open) => !open && setViewingVacancy(null)}>
        <DialogContent className="max-h-[92svh] overflow-y-auto sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>{shownVacancy?.name ?? "Carregando..."}</DialogTitle>
          </DialogHeader>
          {shownVacancy &&
            [
              ["Sobre a vaga", shownVacancy.description],
              ["Requisitos", shownVacancy.requirements],
              ["Responsabilidades", shownVacancy.responsibilities],
            ].map(
              ([title, text]) =>
                text && (
                  <div key={title} className="flex flex-col gap-1">
                    <h4 className="text-sm font-semibold">{title}</h4>
                    <p className="whitespace-pre-line text-sm text-muted-foreground">{text}</p>
                  </div>
                ),
            )}
        </DialogContent>
      </Dialog>
    </>
  )
}
