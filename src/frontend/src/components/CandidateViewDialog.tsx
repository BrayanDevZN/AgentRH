import { useEffect, useState } from "react"
import { FileTextIcon } from "lucide-react"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { toast } from "@/components/ui/toast"
import { api, errorMessage } from "@/lib/api"
import type { CandidateDetail } from "@/lib/types"

/** "Ver" um candidato: o PDF aberto na tela e o texto que o sistema leu do currículo. */
export function CandidateViewDialog({ id, onClose }: { id: number | null; onClose: () => void }) {
  const [detail, setDetail] = useState<CandidateDetail | null>(null)
  const [pdfUrl, setPdfUrl] = useState<string | null>(null)

  useEffect(() => {
    if (id === null) return
    let active = true
    let url: string | null = null
    setDetail(null)
    setPdfUrl(null)
    api.candidates
      .detail(id)
      .then(async (found) => {
        if (!active) return
        setDetail(found)
        if (found.content_type === "application/pdf") {
          url = await api.candidates.fileUrl(id)
          if (active) setPdfUrl(url)
          else URL.revokeObjectURL(url)
        }
      })
      .catch((error) => {
        if (!active) return
        toast.add({ title: "Não foi possível abrir", description: errorMessage(error), type: "error" })
        onClose()
      })
    return () => {
      active = false
      if (url) URL.revokeObjectURL(url)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  const isPdf = detail?.content_type === "application/pdf"

  return (
    <Dialog open={id !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[92svh] gap-3 overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{detail?.title ?? "Currículo"}</DialogTitle>
          <DialogDescription>
            {detail ? `${detail.candidate_name ?? "Candidato"} · ${detail.file_name}` : "Carregando..."}
          </DialogDescription>
        </DialogHeader>
        {detail === null ? (
          <Skeleton className="h-[60svh] rounded-lg" />
        ) : (
          <Tabs defaultValue={isPdf ? "documento" : "texto"}>
            <TabsList>
              {isPdf && <TabsTrigger value="documento">Documento</TabsTrigger>}
              <TabsTrigger value="texto">Conteúdo</TabsTrigger>
            </TabsList>
            {isPdf && (
              <TabsContent value="documento">
                {pdfUrl ? (
                  <iframe title={detail.title} src={pdfUrl} className="h-[65svh] w-full rounded-lg border" />
                ) : (
                  <Skeleton className="h-[65svh] rounded-lg" />
                )}
              </TabsContent>
            )}
            <TabsContent value="texto">
              {detail.content ? (
                <pre className="max-h-[65svh] overflow-y-auto whitespace-pre-wrap rounded-lg border bg-muted/40 p-4 font-sans text-sm leading-relaxed">
                  {detail.content}
                </pre>
              ) : (
                <p className="flex items-center gap-2 rounded-lg border p-4 text-sm text-muted-foreground">
                  <FileTextIcon className="size-4" />
                  Não foi possível ler o texto desse arquivo.
                </p>
              )}
            </TabsContent>
          </Tabs>
        )}
      </DialogContent>
    </Dialog>
  )
}
