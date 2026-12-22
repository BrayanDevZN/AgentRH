import { Safe3D } from "@/components/Safe3D"
import { Link, useNavigate } from "react-router-dom"
import {
  ArrowRightIcon, BriefcaseBusinessIcon, CheckCircle2Icon, ChevronRightIcon, Clock3Icon, FileTextIcon,
  LightbulbIcon, SearchIcon, SendIcon, SparkleIcon, SparklesIcon, UserSearchIcon, type LucideIcon,
} from "lucide-react"
import { lazy, Suspense, useState, type FormEvent } from "react"
import { CountUp } from "@/components/CountUp"
import { PageHeader } from "@/components/PageHeader"
import { StreamingText } from "@/components/StreamingText"
import { StatusBadge } from "@/components/StatusBadge"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Card, CardAction, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Separator } from "@/components/ui/separator"
import { Skeleton } from "@/components/ui/skeleton"
import { api } from "@/lib/api"
import { useCurrentUser } from "@/lib/auth"
import { formatDate } from "@/lib/format"
import { useQuery } from "@/lib/use-query"
import type { ResumeStatus } from "@/lib/types"

const Scene3D = lazy(() => import("@/components/Scene3D"))

function StatCard({ label, count, icon: Icon, caption }: {
  label: string
  count: number | undefined
  icon: LucideIcon
  caption: string
}) {
  return (
    <Card size="sm" data-tilt>
      <CardHeader>
        <CardDescription>{label}</CardDescription>
        <CardAction>
          <span className="bg-brand flex size-9 items-center justify-center rounded-xl text-primary-foreground shadow-[0_8px_20px_-8px_var(--glow)]">
            <Icon className="size-4" />
          </span>
        </CardAction>
        <CardTitle className="text-3xl tabular-nums">
          {count === undefined ? <Skeleton className="h-9 w-14" /> : <CountUp value={count} />}
        </CardTitle>
      </CardHeader>
      <CardContent className="text-xs text-muted-foreground">{caption}</CardContent>
    </Card>
  )
}

// Cores semânticas do tema: não há cores soltas no componente.
const STATUS_BARS: { status: ResumeStatus; label: string; bar: string; dot: string }[] = [
  { status: "aproved", label: "Aprovadas", bar: "bg-success", dot: "bg-success" },
  { status: "pending", label: "Em análise", bar: "bg-warning", dot: "bg-warning" },
  { status: "recuse", label: "Não aprovadas", bar: "bg-destructive", dot: "bg-destructive" },
]

/** O destaque da home: pergunta ao assistente sem sair daqui (a conversa abre já com a mensagem enviada). */
function AssistantHero({ manages }: { manages: boolean }) {
  const navigate = useNavigate()
  const [prompt, setPrompt] = useState("")
  const ask = (value: string) => navigate("/assistente", { state: { prompt: value } })
  const suggestions = [
    "Busca vagas de desenvolvedor pra mim",
    "Cria um currículo pra mim",
    "Quais são minhas candidaturas?",
    ...(manages ? ["Cria uma vaga na minha empresa"] : []),
  ]

  function submit(event: FormEvent) {
    event.preventDefault()
    if (prompt.trim()) ask(prompt.trim())
  }

  return (
    <Card className="glow-border border-0 bg-card/60">
      <Safe3D>
        <Suspense fallback={null}>
          <Scene3D compact className="pointer-events-none absolute inset-y-0 right-0 hidden w-2/5 motion-reduce:hidden lg:block" />
        </Suspense>
      </Safe3D>
      <CardContent className="relative z-10 flex flex-col gap-4 py-2 lg:max-w-[62%]">
        <Badge variant="secondary" className="w-fit">
          <SparkleIcon data-icon="inline-start" /> Assistente com IA
        </Badge>
        <h2 className="text-gradient w-fit pb-1 text-3xl font-semibold tracking-tight text-balance">O que vamos fazer hoje?</h2>
        <p className="min-h-10 text-sm text-muted-foreground">
          <StreamingText
            texts={[
              "Peça um currículo e receba o PDF na conversa…",
              "Procure vagas e candidate-se direto pelo cartão…",
              "Acompanhe suas candidaturas perguntando em uma frase…",
            ]}
          />
        </p>
        <form onSubmit={submit} className="flex items-center gap-2">
          <Input
            value={prompt}
            maxLength={4000}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Pergunte ao assistente…"
            aria-label="Pergunte ao assistente"
            className="h-11 flex-1 bg-background"
          />
          <Button type="submit" size="icon" className="size-11" aria-label="Enviar" disabled={!prompt.trim()}>
            <SendIcon />
          </Button>
        </form>
        <div className="flex flex-wrap gap-2">
          {suggestions.map((text) => (
            <Button key={text} type="button" variant="outline" size="sm" className="rounded-full" onClick={() => ask(text)}>
              {text}
            </Button>
          ))}
        </div>
      </CardContent>
    </Card>
  )
}

function Shortcut({ to, title, text, icon: Icon }: { to: string; title: string; text: string; icon: LucideIcon }) {
  return (
    <Link to={to} className="group rounded-xl focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
      <Card size="sm" data-tilt className="h-full">
        <CardHeader>
          <span className="bg-brand mb-1 flex size-10 items-center justify-center rounded-xl text-primary-foreground shadow-[0_8px_20px_-8px_var(--glow)]">
            <Icon className="size-5" />
          </span>
          <CardTitle className="flex items-center gap-1">
            {title}
            <ArrowRightIcon className="size-4 opacity-0 transition-opacity group-hover:opacity-100" />
          </CardTitle>
          <CardDescription>{text}</CardDescription>
        </CardHeader>
      </Card>
    </Link>
  )
}

export default function Dashboard() {
  const user = useCurrentUser()
  const isAdmin = user.role === "admin"
  const { data } = useQuery(
    async () => {
      const [vacancies, resumes] = await Promise.all([
        api.vacancies.list(),
        isAdmin ? api.resumes.listAll() : api.resumes.listMine(),
      ])
      return { vacancies, resumes }
    },
    { pollMs: 2000, shouldPoll: (d) => d.resumes.some((r) => r.status === "pending") },
  )

  // admin, ou quem tem permissão em alguma empresa: ganha os atalhos de quem contrata
  const { data: companies } = useQuery(async () => api.companies.mine())
  const can = (permission: string) => isAdmin || !!companies?.some((c) => c.my_permissions?.some((p) => p === permission))

  const resumes = data?.resumes ?? []
  const recent = [...resumes].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 4)
  const countStatus = (status: ResumeStatus) => resumes.filter((item) => item.status === status).length
  const vacancyName = (id: number) => data?.vacancies.find((item) => item.id === id)?.name ?? "Vaga indisponível"
  const firstName = user.name.split(" ")[0] || "você"
  const allResumesLink = isAdmin ? "/admin/candidaturas" : "/candidaturas"

  return (
    <>
      <PageHeader
        title={`Olá, ${firstName}`}
        description={isAdmin ? "Confira o panorama do seu processo seletivo." : "Aqui está um resumo da sua jornada profissional."}
        actions={
          <Button render={<Link to="/vagas" />}>
            <SearchIcon data-icon="inline-start" />
            Explorar vagas
          </Button>
        }
      />

      <AssistantHero manages={can("vacancies")} />

      <section aria-label="Buscas" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Shortcut to="/recomendacoes" icon={SparklesIcon} title="Vagas para você" text="A IA compara seu currículo com as vagas abertas." />
        <Shortcut to="/vagas" icon={SearchIcon} title="Explorar vagas" text="Navegue por todas as oportunidades publicadas." />
        {can("resumes") && (
          <Shortcut to="/buscar-candidatos" icon={UserSearchIcon} title="Buscar candidatos" text="Encontre os currículos que combinam com a vaga." />
        )}
        <Shortcut to="/assistente" icon={SparkleIcon} title="Assistente" text="Currículos, vagas e candidaturas em uma conversa." />
      </section>

      <section aria-label="Indicadores da plataforma" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Vagas disponíveis" count={data?.vacancies.length} icon={BriefcaseBusinessIcon} caption="Oportunidades publicadas" />
        <StatCard
          label={isAdmin ? "Candidaturas recebidas" : "Minhas candidaturas"}
          count={data?.resumes.length}
          icon={FileTextIcon}
          caption="Inscrições registradas"
        />
        <StatCard label="Em análise" count={data ? countStatus("pending") : undefined} icon={Clock3Icon} caption="Aguardando avaliação" />
        <StatCard label="Aprovadas" count={data ? countStatus("aproved") : undefined} icon={CheckCircle2Icon} caption="Resultados positivos" />
      </section>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <CardTitle>Candidaturas recentes</CardTitle>
            <CardDescription>Últimas movimentações da sua jornada.</CardDescription>
            <CardAction>
              <Button variant="ghost" size="sm" render={<Link to={allResumesLink} />}>
                Ver todas <ArrowRightIcon data-icon="inline-end" />
              </Button>
            </CardAction>
          </CardHeader>
          <CardContent>
            {!data ? (
              <Skeleton className="h-40 w-full" />
            ) : recent.length === 0 ? (
              <Empty>
                <EmptyHeader>
                  <EmptyMedia variant="icon">
                    <FileTextIcon />
                  </EmptyMedia>
                  <EmptyTitle>Nenhuma candidatura por enquanto</EmptyTitle>
                  <EmptyDescription>
                    {isAdmin ? "As candidaturas recebidas aparecerão aqui." : "Que tal encontrar uma vaga que combine com você?"}
                  </EmptyDescription>
                </EmptyHeader>
                <EmptyContent>
                  <Button variant="outline" render={<Link to="/vagas" />}>
                    Explorar oportunidades <ArrowRightIcon data-icon="inline-end" />
                  </Button>
                </EmptyContent>
              </Empty>
            ) : (
              <ul className="flex flex-col">
                {recent.map((resume, index) => (
                  <li key={resume.id}>
                    {index > 0 && <Separator />}
                    <Link to={allResumesLink} className="flex items-center gap-3 rounded-lg py-3 transition-colors hover:bg-muted/50">
                      <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
                        <FileTextIcon className="size-4" />
                      </span>
                      <span className="flex min-w-0 flex-1 flex-col">
                        <span className="truncate text-sm font-medium">{vacancyName(resume.vacancy_id)}</span>
                        <span className="truncate text-xs text-muted-foreground">
                          {formatDate(resume.created_at)} · {resume.file_name}
                        </span>
                      </span>
                      <StatusBadge status={resume.status} />
                      <ChevronRightIcon className="size-4 text-muted-foreground" />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Status das candidaturas</CardTitle>
            <CardDescription>Visão geral dos resultados.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <p className="text-4xl font-semibold tracking-tight tabular-nums">
              {data ? resumes.length : "—"}
              <span className="ml-2 text-sm font-normal text-muted-foreground">candidaturas</span>
            </p>
            <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-muted" role="img" aria-label="Distribuição das candidaturas por status">
              {STATUS_BARS.map(({ status, bar }) => (
                <span
                  key={status}
                  className={`${bar} transition-[width] duration-1000 ease-out`}
                  style={{ width: resumes.length ? `${(countStatus(status) / resumes.length) * 100}%` : "0%" }}
                />
              ))}
            </div>
            <ul className="flex flex-col gap-2">
              {STATUS_BARS.map(({ status, label, dot }) => (
                <li key={status} className="flex items-center justify-between text-sm">
                  <span className="flex items-center gap-2 text-muted-foreground">
                    <span className={`size-2 rounded-full ${dot}`} /> {label}
                  </span>
                  <span className="font-medium tabular-nums">{data ? countStatus(status) : "—"}</span>
                </li>
              ))}
            </ul>
          </CardContent>
          <CardFooter>
            <Button variant="outline" size="sm" className="w-full" render={<Link to={allResumesLink} />}>
              Acompanhar detalhes <ArrowRightIcon data-icon="inline-end" />
            </Button>
          </CardFooter>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <CardTitle>Oportunidades em destaque</CardTitle>
            <CardDescription>Explore as vagas disponíveis na plataforma.</CardDescription>
            <CardAction>
              <Button variant="ghost" size="sm" render={<Link to="/vagas" />}>
                Todas as vagas <ArrowRightIcon data-icon="inline-end" />
              </Button>
            </CardAction>
          </CardHeader>
          <CardContent>
            {!data ? (
              <Skeleton className="h-36 w-full" />
            ) : data.vacancies.length === 0 ? (
              <p className="py-6 text-center text-sm text-muted-foreground">Nenhuma vaga publicada ainda.</p>
            ) : (
              <ul className="flex flex-col">
                {data.vacancies.slice(0, 3).map((vacancy, index) => (
                  <li key={vacancy.id}>
                    {index > 0 && <Separator />}
                    <Link to="/vagas" className="flex items-center gap-3 rounded-lg py-3 transition-colors hover:bg-muted/50">
                      <span className="flex size-10 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-primary/10 text-primary">
                        {vacancy.has_photo ? (
                          <img src={api.vacancies.photoUrl(vacancy.id)} alt="" loading="lazy" className="size-full object-cover" />
                        ) : (
                          <BriefcaseBusinessIcon className="size-5" />
                        )}
                      </span>
                      <span className="flex min-w-0 flex-1 flex-col">
                        <span className="truncate text-sm font-medium">{vacancy.name}</span>
                        <span className="truncate text-xs text-muted-foreground">
                          {vacancy.company_name ?? "RhHub"} · Oportunidade aberta
                        </span>
                      </span>
                      <Badge variant="secondary">Aberta</Badge>
                      <ChevronRightIcon className="size-4 text-muted-foreground" />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card className="bg-primary/5">
          <CardHeader>
            <span className="flex size-9 items-center justify-center rounded-lg bg-primary/10 text-primary">
              <LightbulbIcon className="size-5" />
            </span>
            <CardTitle>Seu currículo faz a diferença.</CardTitle>
            <CardDescription>
              Mantenha seus currículos salvos atualizados: eles alimentam a análise da IA, as recomendações de vagas e os
              convites das empresas.
            </CardDescription>
          </CardHeader>
          <CardFooter className="mt-auto flex flex-wrap gap-2">
            <Button size="sm" render={<Link to="/curriculos" />}>
              Meus currículos
            </Button>
            <Button size="sm" variant="outline" render={<Link to="/recomendacoes" />}>
              Vagas para você
            </Button>
          </CardFooter>
        </Card>
      </div>
    </>
  )
}
