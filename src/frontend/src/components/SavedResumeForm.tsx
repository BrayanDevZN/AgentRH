import { useState, type FormEvent } from "react"
import { SaveIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { toast } from "@/components/ui/toast"
import { api, errorMessage } from "@/lib/api"
import type { SavedResume } from "@/lib/types"

/** Cadastro de um currículo: o nome que a pessoa escolhe e o arquivo (PDF ou DOCX). */
export function SavedResumeForm({
  onSaved,
  onCancel,
}: {
  onSaved: (saved: SavedResume) => void
  onCancel?: () => void
}) {
  const [title, setTitle] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    event.stopPropagation()
    if (!file || !title.trim()) return
    setBusy(true)
    try {
      const saved = await api.savedResumes.create(title.trim(), file)
      toast.add({ title: "Currículo salvo", description: saved.title, type: "success" })
      onSaved(saved)
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-4">
      <FieldGroup>
        <Field>
          <FieldLabel htmlFor="saved-title">Nome do currículo *</FieldLabel>
          <Input
            id="saved-title"
            required
            maxLength={80}
            placeholder="Ex.: Currículo para tecnologia"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </Field>
        <Field>
          <FieldLabel htmlFor="saved-file">Arquivo (PDF ou DOCX) *</FieldLabel>
          <Input
            id="saved-file"
            type="file"
            required
            accept="application/pdf,.pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,.docx"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          <FieldDescription>Até 5 MB. Você pode guardar até 10 currículos.</FieldDescription>
        </Field>
      </FieldGroup>
      <div className="flex justify-end gap-2">
        {onCancel && (
          <Button type="button" variant="outline" onClick={onCancel}>
            Cancelar
          </Button>
        )}
        <Button type="submit" disabled={busy || !file || !title.trim()}>
          {busy ? <Spinner data-icon="inline-start" /> : <SaveIcon data-icon="inline-start" />}
          Salvar currículo
        </Button>
      </div>
    </form>
  )
}
