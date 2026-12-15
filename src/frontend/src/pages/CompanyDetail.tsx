import { useMemo, useState, type FormEvent } from "react"
import { Link, useNavigate, useParams } from "react-router-dom"
import { ArrowLeftIcon, ExternalLinkIcon, UsersIcon, LogOutIcon, MailIcon, MapPinIcon, PencilIcon, Trash2Icon, XIcon } from "lucide-react"
import { CompanyFormDialog } from "@/components/CompanyFormDialog"
import { CompanyLogo } from "@/components/CompanyLogo"
import { ResumeTable } from "@/components/ResumeTable"
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
  AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { toast } from "@/components/ui/toast"
import { api, errorMessage } from "@/lib/api"
import { useCurrentUser } from "@/lib/auth"
import { formatDate, initials } from "@/lib/format"
import {
  ALL_PERMISSIONS, PERMISSION_LABEL, STATUS_LABEL, formatCnpj, type Company, type CompanyMember, type CompanyPermission,
  type ResumeStatus, type Vacancy,
} from "@/lib/types"
import { useQuery } from "@/lib/use-query"

/** Caixas de seleção das permissões; `allowed` limita o que a pessoa que concede pode marcar (ninguém dá o que não tem). */
function PermissionPicker({
  value,
  onChange,
  allowed,
  disabled,
}: {
  value: CompanyPermission[]
  onChange: (next: CompanyPermission[]) => void
  allowed: CompanyPermission[]
  disabled?: boolean
}) {
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      {ALL_PERMISSIONS.map((permission) => {
        const checked = value.includes(permission)
        const locked = disabled || (!allowed.includes(permission) && !checked)
        return (
          <label
            key={permission}
            className={`flex items-start gap-2 rounded-lg border p-2.5 text-sm ${locked ? "opacity-50" : "cursor-pointer hover:bg-muted/50"}`}
          >
            <input
              type="checkbox"
              className="mt-0.5 size-4 accent-primary"
              checked={checked}
              disabled={locked}
              onChange={() => onChange(checked ? value.filter((p) => p !== permission) : [...value, permission])}
            />
            <span>
              <span className="font-medium">{PERMISSION_LABEL[permission].label}</span>
              <span className="block text-xs text-muted-foreground">{PERMISSION_LABEL[permission].hint}</span>
            </span>
          </label>
        )
      })}
    </div>
  )
}

function MemberRow({
  company,
  member,
  me,
  canManage,
  allowed,
  onChanged,
}: {
  company: Company
  member: CompanyMember
  me: string
  canManage: boolean
  allowed: CompanyPermission[]
  onChanged: () => void
}) {
  const [editing, setEditing] = useState(false)
  const [permissions, setPermissions] = useState<CompanyPermission[]>(member.permissions)
  const [busy, setBusy] = useState(false)
  const isMe = member.user_id === me

  async function save() {
    setBusy(true)
    try {
      await api.companies.setPermissions(company.id, member.user_id, permissions)
      toast.add({ title: "Permissões atualizadas", type: "success" })
      setEditing(false)
      onChanged()
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    try {
      await api.companies.removeMember(company.id, member.user_id)
      toast.add({ title: isMe ? "Você saiu da empresa" : `${member.name} foi removido(a)`, type: "success" })
      onChanged()
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    }
  }

  return (
    <div className="flex flex-col gap-3 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-semibold">
          {initials(member.name)}
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium">{member.name}{isMe && " (você)"}</p>
          <p className="truncate text-xs text-muted-foreground">{member.email}</p>
        </div>
        {member.owner ? (
          <Badge>Dona</Badge>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {member.permissions.length === 0 ? (
              <span className="text-xs text-muted-foreground">Sem permissões especiais</span>
            ) : (
              member.permissions.map((p) => <Badge key={p} variant="secondary">{PERMISSION_LABEL[p].label}</Badge>)
            )}
          </div>
        )}
        {!member.owner && canManage && !isMe && (
          <Button size="sm" variant="outline" onClick={() => setEditing((v) => !v)}>
            <PencilIcon data-icon="inline-start" />
            Permissões
          </Button>
        )}
        {!member.owner && (canManage || isMe) && (
          <Button size="sm" variant="ghost" onClick={remove}>
            {isMe ? <LogOutIcon data-icon="inline-start" /> : <Trash2Icon data-icon="inline-start" />}
            {isMe ? "Sair" : "Remover"}
          </Button>
        )}
      </div>
      {editing && (
        <div className="flex flex-col gap-3">
          <PermissionPicker value={permissions} onChange={setPermissions} allowed={allowed} />
          <div className="flex justify-end gap-2">
            <Button size="sm" variant="outline" onClick={() => { setPermissions(member.permissions); setEditing(false) }}>Cancelar</Button>
            <Button size="sm" onClick={save} disabled={busy}>
              {busy && <Spinner data-icon="inline-start" />}
              Salvar
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}

function TeamTab({ company, can, onChanged }: { company: Company; can: (p: CompanyPermission) => boolean; onChanged: () => void }) {
  const user = useCurrentUser()
  const manage = can("members")
  const allowed = company.my_permissions ?? []
  const { data: members, reload: reloadMembers } = useQuery(() => api.companies.members(company.id))
  const { data: invitations, reload: reloadInvitations } = useQuery(() =>
    manage ? api.companies.invitations(company.id) : Promise.resolve([]),
  )
  const [email, setEmail] = useState("")
  const [permissions, setPermissions] = useState<CompanyPermission[]>([])
  const [busy, setBusy] = useState(false)

  async function handleInvite(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    try {
      await api.companies.invite(company.id, email, permissions)
      toast.add({ title: "Convite enviado", description: `${email} vai ver o convite na aba Empresas.`, type: "success" })
      setEmail("")
      setPermissions([])
      reloadInvitations()
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-5">
      {manage && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Convidar funcionário</CardTitle>
            <CardDescription>
              A pessoa precisa de uma conta com o e-mail @gmail.com convidado. Você só concede permissões que você mesmo tem.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleInvite}>
              <FieldGroup>
                <Field>
                  <FieldLabel htmlFor="invite-email">E-mail</FieldLabel>
                  <Input id="invite-email" type="email" required placeholder="funcionario@gmail.com" value={email} onChange={(e) => setEmail(e.target.value)} />
                </Field>
                <Field>
                  <FieldLabel>Permissões</FieldLabel>
                  <PermissionPicker value={permissions} onChange={setPermissions} allowed={allowed} />
                </Field>
                <Button type="submit" className="self-end" disabled={busy}>
                  {busy ? <Spinner data-icon="inline-start" /> : <MailIcon data-icon="inline-start" />}
                  Enviar convite
                </Button>
              </FieldGroup>
            </form>
          </CardContent>
        </Card>
      )}

      {manage && invitations && invitations.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Convites pendentes</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-2">
            {invitations.map((invitation) => (
              <div key={invitation.id} className="flex flex-wrap items-center gap-3 rounded-lg border p-3">
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{invitation.email}</p>
                  <p className="text-xs text-muted-foreground">
                    {invitation.permissions.length === 0
                      ? "Sem permissões especiais"
                      : invitation.permissions.map((p) => PERMISSION_LABEL[p].label).join(", ")}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={async () => {
                    try {
                      await api.companies.cancelInvitation(company.id, invitation.id)
                      reloadInvitations()
                    } catch (error) {
                      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
                    }
                  }}
                >
                  <XIcon data-icon="inline-start" />
                  Cancelar
                </Button>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Equipe</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {!members ? (
            <Skeleton className="h-16" />
          ) : (
            members.map((member) => (
              <MemberRow
                key={member.user_id}
                company={company}
                member={member}
                me={user.public_id}
                canManage={manage}
                allowed={allowed}
                onChanged={() => { reloadMembers(); onChanged() }}
              />
            ))
          )}
        </CardContent>
      </Card>
    </div>
  )
}

/** Candidaturas das vagas da empresa: filtra por vaga e por status, e quem pode move os aprovados de etapa. */
function ApplicationsTab({ vacancies, vacancyId, onVacancy }: {
  vacancies: Vacancy[]
  vacancyId: number | null
  onVacancy: (id: number | null) => void
}) {
  const [status, setStatus] = useState<"all" | ResumeStatus>("all")
  const { data, reload } = useQuery(
    async () => ({ resumes: await api.resumes.listAll() }),
    { pollMs: 2000, shouldPoll: (d) => d.resumes.some((r) => r.status === "pending") },
  )

  const resumes = useMemo(() => {
    if (!data) return null
    const own = new Set(vacancies.map((v) => v.id))
    return data.resumes.filter(
      (r) => own.has(r.vacancy_id) && (vacancyId === null || r.vacancy_id === vacancyId) && (status === "all" || r.status === status),
    )
  }, [data, vacancies, vacancyId, status])

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <Select
          items={[{ value: "all", label: "Todas as vagas" }, ...vacancies.map((v) => ({ value: String(v.id), label: v.name }))]}
          value={vacancyId === null ? "all" : String(vacancyId)}
          onValueChange={(value) => onVacancy(value && value !== "all" ? Number(value) : null)}
        >
          <SelectTrigger className="w-64" aria-label="Filtrar por vaga">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">Todas as vagas</SelectItem>
              {vacancies.map((v) => (
                <SelectItem key={v.id} value={String(v.id)}>{v.name}</SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
        <ToggleGroup variant="outline" value={[status]} onValueChange={(value: string[]) => value[0] && setStatus(value[0] as "all" | ResumeStatus)}>
          <ToggleGroupItem value="all">Todas</ToggleGroupItem>
          <ToggleGroupItem value="pending">{STATUS_LABEL.pending}</ToggleGroupItem>
          <ToggleGroupItem value="aproved">{STATUS_LABEL.aproved}</ToggleGroupItem>
          <ToggleGroupItem value="recuse">{STATUS_LABEL.recuse}</ToggleGroupItem>
        </ToggleGroup>
      </div>
      <ResumeTable
        resumes={resumes}
        vacancies={vacancies}
        reviewing
        emptyDescription="Nenhuma candidatura com esse filtro ainda."
        onChanged={reload}
      />
    </div>
  )
}

export default function CompanyDetail() {
  const { id } = useParams()
  const companyId = Number(id)
  const navigate = useNavigate()
  const user = useCurrentUser()
  const [version, setVersion] = useState(() => Date.now())
  const [editOpen, setEditOpen] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [tab, setTab] = useState<string>("vagas")
  const [applicationsOf, setApplicationsOf] = useState<number | null>(null)
  const { data, loading, reload } = useQuery(async () => {
    const [company, vacancies] = await Promise.all([api.companies.get(companyId), api.vacancies.list(companyId)])
    return { company, vacancies }
  })

  if (loading) return <Skeleton className="h-64" />
  if (!data) {
    return (
      <Empty>
        <EmptyHeader>
          <EmptyTitle>Empresa não encontrada</EmptyTitle>
          <EmptyDescription><Link to="/empresas" className="underline">Voltar para as empresas</Link></EmptyDescription>
        </EmptyHeader>
      </Empty>
    )
  }

  const { company, vacancies } = data
  const isMember = company.my_permissions !== undefined
  const can = (p: CompanyPermission) => !!company.my_permissions?.includes(p)

  async function confirmDelete() {
    try {
      await api.companies.remove(company.id)
      toast.add({ title: "Empresa excluída", type: "success" })
      navigate("/empresas")
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    }
  }

  return (
    <>
      <Link to="/empresas" className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeftIcon className="size-4" /> Empresas
      </Link>

      <Card>
        <CardContent className="flex flex-col gap-4 sm:flex-row sm:items-start">
          <CompanyLogo company={company} version={version} className="size-24" />
          <div className="flex min-w-0 flex-1 flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-semibold tracking-tight">{company.name}</h1>
              <Badge>{company.niche}</Badge>
              {company.is_owner && <Badge variant="secondary">Dona</Badge>}
            </div>
            <p className="text-sm text-muted-foreground">CNPJ {formatCnpj(company.cnpj)} · desde {formatDate(company.created_at)}</p>
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted-foreground">
              {company.location && <span className="flex items-center gap-1"><MapPinIcon className="size-4" />{company.location}</span>}
              {company.instagram && (
                <a href={`https://instagram.com/${company.instagram}`} target="_blank" rel="noreferrer noopener" className="flex items-center gap-1 underline underline-offset-4">
                  <ExternalLinkIcon className="size-4" />@{company.instagram}
                </a>
              )}
              {company.website && (
                <a href={company.website} target="_blank" rel="noreferrer noopener" className="flex items-center gap-1 underline underline-offset-4">
                  <ExternalLinkIcon className="size-4" />{company.website.replace(/^https?:\/\//, "")}
                </a>
              )}
            </div>
            {company.description && <p className="whitespace-pre-line text-sm">{company.description}</p>}
          </div>
          <div className="flex gap-2">
            {can("company") && (
              <Button variant="outline" onClick={() => setEditOpen(true)}>
                <PencilIcon data-icon="inline-start" />
                Editar
              </Button>
            )}
            {(company.is_owner || user.role === "admin") && (
              <Button variant="outline" onClick={() => setDeleting(true)}>
                <Trash2Icon data-icon="inline-start" />
                Excluir
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      <Tabs value={tab} onValueChange={(value) => setTab(String(value))}>
        <TabsList>
          <TabsTrigger value="vagas">Vagas ({vacancies.length})</TabsTrigger>
          {can("resumes") && <TabsTrigger value="candidaturas">Candidaturas</TabsTrigger>}
          {isMember && <TabsTrigger value="equipe">Equipe ({company.members})</TabsTrigger>}
        </TabsList>
        <TabsContent value="vagas" className="mt-4">
          {vacancies.length === 0 ? (
            <Empty>
              <EmptyHeader>
                <EmptyTitle>Nenhuma vaga publicada</EmptyTitle>
                <EmptyDescription>
                  {can("vacancies") ? <>Publique a primeira em <Link to="/vagas" className="underline">Vagas</Link>.</> : "Volte mais tarde."}
                </EmptyDescription>
              </EmptyHeader>
            </Empty>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {vacancies.map((vacancy) => (
                <div key={vacancy.id} className="flex flex-col gap-2 rounded-lg border p-4 transition hover:bg-muted/50">
                  <Link to="/vagas">
                    <p className="font-medium">{vacancy.name}</p>
                    <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">{vacancy.description}</p>
                    <p className="mt-2 text-xs text-muted-foreground">
                      Publicada em {formatDate(vacancy.created_at)}
                      {vacancy.applicants !== undefined && ` · ${vacancy.applicants} candidato(s)`}
                    </p>
                  </Link>
                  {can("resumes") && (
                    <Button
                      variant="outline"
                      size="sm"
                      className="self-start"
                      onClick={() => {
                        setApplicationsOf(vacancy.id)
                        setTab("candidaturas")
                      }}
                    >
                      <UsersIcon data-icon="inline-start" />
                      Ver candidaturas
                    </Button>
                  )}
                </div>
              ))}
            </div>
          )}
        </TabsContent>
        {can("resumes") && (
          <TabsContent value="candidaturas" className="mt-4">
            <ApplicationsTab vacancies={vacancies} vacancyId={applicationsOf} onVacancy={setApplicationsOf} />
          </TabsContent>
        )}
        {isMember && (
          <TabsContent value="equipe" className="mt-4">
            <TeamTab company={company} can={can} onChanged={reload} />
          </TabsContent>
        )}
      </Tabs>

      <CompanyFormDialog
        company={company}
        version={version}
        open={editOpen}
        onOpenChange={setEditOpen}
        onSaved={() => { setVersion(Date.now()); reload() }}
      />

      <AlertDialog open={deleting} onOpenChange={setDeleting}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Excluir {company.name}?</AlertDialogTitle>
            <AlertDialogDescription>
              As vagas, as candidaturas e a equipe da empresa também serão apagadas. Essa ação não pode ser desfeita.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancelar</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={confirmDelete}>Excluir</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
