import { useState } from "react"
import { Link } from "react-router-dom"
import { BuildingIcon, CheckIcon, MailIcon, XIcon } from "lucide-react"
import { PageHeader } from "@/components/PageHeader"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { toast } from "@/components/ui/toast"
import { api, errorMessage } from "@/lib/api"
import { formatDate } from "@/lib/format"
import { INVITE_LABEL, type VacancyInvite } from "@/lib/types"
import { useQuery } from "@/lib/use-query"

export default function Invitations() {
  const { data, reload } = useQuery(() => api.vacancyInvitations.listMine())
  const [busy, setBusy] = useState<number | null>(null)

  async function answer(invite: VacancyInvite, accept: boolean) {
    setBusy(invite.id)
    try {
      if (accept) {
        await api.vacancyInvitations.accept(invite.id)
        toast.add({
          title: "Candidatura enviada",
          description: "A IA está analisando seu currículo. Acompanhe em Minhas candidaturas.",
          type: "success",
        })
      } else {
        await api.vacancyInvitations.decline(invite.id)
        toast.add({ title: "Convite recusado", type: "success" })
      }
      reload()
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      <PageHeader
        title="Convites"
        description="Empresas que acharam seu currículo parecido com uma vaga. Aceitar é se candidatar com o currículo do convite."
      />

      {data === null || data === undefined ? (
        <div className="grid gap-3">
          {[0, 1].map((i) => (
            <Skeleton key={i} className="h-24 rounded-xl" />
          ))}
        </div>
      ) : data.length === 0 ? (
        <Empty className="border">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <MailIcon />
            </EmptyMedia>
            <EmptyTitle>Nenhum convite por enquanto</EmptyTitle>
            <EmptyDescription>Mantenha seus currículos salvos: as empresas encontram você por eles.</EmptyDescription>
          </EmptyHeader>
          <Button variant="outline" render={<Link to="/curriculos" />}>
            Meus currículos
          </Button>
        </Empty>
      ) : (
        <div className="grid gap-3">
          {data.map((invite) => (
            <Card key={invite.id} className="flex-row flex-wrap items-center gap-3 p-4">
              <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                <BuildingIcon className="size-5" />
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{invite.vacancy_name ?? "Vaga removida"}</p>
                <p className="truncate text-sm text-muted-foreground">
                  {invite.company_name ?? "Empresa"}
                  {invite.resume_title ? ` · currículo "${invite.resume_title}"` : ""}
                </p>
                <p className="text-xs text-muted-foreground">Recebido em {formatDate(invite.created_at)}</p>
              </div>
              {invite.status === "pending" ? (
                <div className="flex gap-2">
                  <Button variant="outline" size="sm" disabled={busy === invite.id} onClick={() => answer(invite, false)}>
                    <XIcon data-icon="inline-start" />
                    Recusar
                  </Button>
                  <Button size="sm" disabled={busy === invite.id} onClick={() => answer(invite, true)}>
                    {busy === invite.id ? <Spinner data-icon="inline-start" /> : <CheckIcon data-icon="inline-start" />}
                    Aceitar
                  </Button>
                </div>
              ) : (
                <Badge variant={invite.status === "declined" ? "destructive" : "default"}>{INVITE_LABEL[invite.status]}</Badge>
              )}
            </Card>
          ))}
        </div>
      )}
    </>
  )
}
