import { useEffect, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { BriefcaseBusinessIcon, CheckIcon, MapPinIcon, PlusIcon, SearchIcon, UsersIcon, XIcon } from "lucide-react"
import { CompanyFormDialog } from "@/components/CompanyFormDialog"
import { CompanyLogo } from "@/components/CompanyLogo"
import { PageHeader } from "@/components/PageHeader"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { toast } from "@/components/ui/toast"
import { api, errorMessage } from "@/lib/api"
import { PERMISSION_LABEL, formatCnpj, type Company, type Invitation } from "@/lib/types"
import { useQuery } from "@/lib/use-query"

const ALL = "__all__"

export default function Companies() {
  const navigate = useNavigate()
  const [search, setSearch] = useState("")
  const [niche, setNiche] = useState(ALL)
  const [companies, setCompanies] = useState<Company[] | null>(null)
  const [formOpen, setFormOpen] = useState(false)
  const { data: niches, reload: reloadNiches } = useQuery(() => api.companies.niches())
  const { data: invitations, reload: reloadInvitations } = useQuery(() => api.companies.myInvitations())

  // A busca espera o fim da digitação (300 ms) antes de ir ao servidor.
  useEffect(() => {
    let cancelled = false
    const timer = setTimeout(() => {
      api.companies
        .search(search, niche === ALL ? "" : niche)
        .then((found) => !cancelled && setCompanies(found))
        .catch((error) => toast.add({ title: "Erro", description: errorMessage(error), type: "error" }))
    }, 300)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [search, niche])

  async function answer(invitation: Invitation, accept: boolean) {
    try {
      if (accept) {
        const company = await api.companies.acceptInvitation(invitation.id)
        toast.add({ title: `Você entrou em ${company.name}`, type: "success" })
        navigate(`/empresas/${company.id}`)
      } else {
        await api.companies.declineInvitation(invitation.id)
        reloadInvitations()
      }
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    }
  }

  const nicheItems = [{ value: ALL, label: "Todos os nichos" }, ...(niches ?? []).map((n) => ({ value: n, label: n }))]

  return (
    <>
      <PageHeader
        title="Empresas"
        description="Pesquise empresas por nome, nicho, cidade ou CNPJ. Para publicar vagas, cadastre a sua empresa."
        actions={
          <Button onClick={() => setFormOpen(true)}>
            <PlusIcon data-icon="inline-start" />
            Cadastrar empresa
          </Button>
        }
      />

      {invitations && invitations.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Convites para você</CardTitle>
            <CardDescription>Aceite para fazer parte da equipe da empresa.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {invitations.map((invitation) => (
              <div key={invitation.id} className="flex flex-wrap items-center gap-3 rounded-lg border p-3">
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{invitation.company_name}</p>
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    {invitation.permissions.length === 0 ? (
                      <span className="text-xs text-muted-foreground">Sem permissões especiais</span>
                    ) : (
                      invitation.permissions.map((p) => (
                        <Badge key={p} variant="secondary">{PERMISSION_LABEL[p].label}</Badge>
                      ))
                    )}
                  </div>
                </div>
                <Button size="sm" onClick={() => answer(invitation, true)}>
                  <CheckIcon data-icon="inline-start" />
                  Aceitar
                </Button>
                <Button size="sm" variant="outline" onClick={() => answer(invitation, false)}>
                  <XIcon data-icon="inline-start" />
                  Recusar
                </Button>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      <div className="flex flex-col gap-3 sm:flex-row">
        <InputGroup className="max-w-sm">
          <InputGroupInput placeholder="Buscar empresas" value={search} onChange={(e) => setSearch(e.target.value)} />
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
        </InputGroup>
        <Select items={nicheItems} value={niche} onValueChange={(value) => setNiche((value as string) ?? ALL)}>
          <SelectTrigger className="w-full sm:w-56" aria-label="Filtrar por nicho">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {nicheItems.map((item) => (
                <SelectItem key={item.value} value={item.value}>{item.label}</SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </div>

      {!companies ? (
        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-44" />
          ))}
        </div>
      ) : companies.length === 0 ? (
        <Empty>
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <BriefcaseBusinessIcon />
            </EmptyMedia>
            <EmptyTitle>Nenhuma empresa encontrada</EmptyTitle>
            <EmptyDescription>Mude a busca ou cadastre a sua empresa.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {companies.map((company) => (
            <Link key={company.id} to={`/empresas/${company.id}`} className="block outline-none focus-visible:ring-2 focus-visible:ring-ring">
              <Card className="h-full transition-all duration-200 hover:-translate-y-0.5 hover:shadow-xl hover:ring-foreground/20">
                <CardHeader className="flex-row items-center gap-3">
                  <CompanyLogo company={company} className="size-14" />
                  <div className="min-w-0">
                    <CardTitle className="truncate text-base">{company.name}</CardTitle>
                    <CardDescription>{formatCnpj(company.cnpj)}</CardDescription>
                  </div>
                </CardHeader>
                <CardContent className="flex flex-col gap-3">
                  <div className="flex flex-wrap gap-1.5">
                    <Badge>{company.niche}</Badge>
                    {company.is_owner && <Badge variant="secondary">Sua empresa</Badge>}
                    {!company.is_owner && company.my_permissions && <Badge variant="secondary">Você é da equipe</Badge>}
                  </div>
                  {company.description && <p className="line-clamp-2 text-sm text-muted-foreground">{company.description}</p>}
                  <div className="mt-auto flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
                    {company.location && (
                      <span className="flex items-center gap-1"><MapPinIcon className="size-3.5" />{company.location}</span>
                    )}
                    <span className="flex items-center gap-1"><BriefcaseBusinessIcon className="size-3.5" />{company.vacancies} {company.vacancies === 1 ? "vaga" : "vagas"}</span>
                    <span className="flex items-center gap-1"><UsersIcon className="size-3.5" />{company.members} {company.members === 1 ? "pessoa" : "pessoas"}</span>
                  </div>
                </CardContent>
              </Card>
            </Link>
          ))}
        </div>
      )}

      <CompanyFormDialog
        company={null}
        version={0}
        open={formOpen}
        onOpenChange={setFormOpen}
        onSaved={(saved) => {
          reloadNiches()
          navigate(`/empresas/${saved.id}`)
        }}
      />
    </>
  )
}
