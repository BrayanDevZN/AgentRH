import { useEffect, useState } from "react"
import { DownloadIcon, FileTextIcon, XIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { toast } from "@/components/ui/toast"
import { api, errorMessage } from "@/lib/api"
import type { AssistantResume } from "@/lib/types"

/** O cartão que aparece na conversa. */
export function ResumeCard({ resume, onOpen }: { resume: AssistantResume; onOpen: (r: AssistantResume) => void }) {
  return (
    <button
      type="button"
      onClick={() => onOpen(resume)}
      className="flex w-full max-w-xs items-center gap-3 rounded-xl border bg-background px-3 py-2.5 text-left hover:bg-muted"
    >
      <FileTextIcon className="size-5 shrink-0 text-muted-foreground" />
      <span className="min-w-0">
        <span className="block truncate text-sm font-medium">{resume.title}</span>
        <span className="block text-xs text-muted-foreground">Currículo · abrir</span>
      </span>
    </button>
  )
}

/** A prévia ao lado da conversa (no celular, por cima da tela). */
export function ResumePanel({ resume, onClose }: { resume: AssistantResume; onClose: () => void }) {
  const [url, setUrl] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let current = true
    let created: string | null = null
    setUrl(null)
    setError(null)
    api.savedResumes
      .content(resume.id)
      .then((blob) => {
        if (!current) return
        created = URL.createObjectURL(blob)
        setUrl(created)
      })
      .catch((failure) => current && setError(errorMessage(failure)))
    return () => {
      current = false
      if (created) URL.revokeObjectURL(created)
    }
  }, [resume])

  async function download() {
    try {
      await api.savedResumes.download({ id: resume.id, file_name: `${resume.title}.pdf` })
    } catch (failure) {
      toast.add({ title: "Erro", description: errorMessage(failure), type: "error" })
    }
  }

  return (
    <aside
      aria-label="Prévia do currículo"
      className="fixed inset-0 z-50 flex flex-col bg-card lg:static lg:z-auto lg:h-[68svh] lg:rounded-xl lg:border"
    >
      <header className="flex items-center gap-2 border-b p-3">
        <h2 className="min-w-0 flex-1 truncate text-sm font-medium">{resume.title}</h2>
        <Button variant="outline" size="icon-sm" aria-label="Baixar currículo" disabled={!url} onClick={download}>
          <DownloadIcon />
        </Button>
        <Button variant="ghost" size="icon-sm" aria-label="Fechar prévia" onClick={onClose}>
          <XIcon />
        </Button>
      </header>
      <div className="min-h-0 flex-1">
        {error ? (
          <p className="p-4 text-sm text-destructive">{error}</p>
        ) : url ? (
          <iframe src={url} title={resume.title} className="size-full" />
        ) : (
          <Skeleton className="m-4 h-40" />
        )}
      </div>
    </aside>
  )
}
