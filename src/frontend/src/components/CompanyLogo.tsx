import { useState } from "react"
import { Building2Icon } from "lucide-react"
import { cn } from "cn"
import { api } from "@/lib/api"
import type { Company } from "@/lib/types"

/** Logo da empresa: a foto, ou um ícone quando ela não tem (ou não carrega). */
export function CompanyLogo({ company, version = 0, className }: { company: Pick<Company, "id" | "has_photo">; version?: number; className?: string }) {
  const [failed, setFailed] = useState(false)
  return (
    <div className={cn("flex shrink-0 items-center justify-center overflow-hidden rounded-xl bg-muted text-muted-foreground", className)}>
      {company.has_photo && !failed ? (
        <img
          src={api.companies.photoUrl(company.id, version)}
          alt=""
          className="size-full object-cover"
          onError={() => setFailed(true)}
        />
      ) : (
        <Building2Icon className="size-1/2" />
      )}
    </div>
  )
}
