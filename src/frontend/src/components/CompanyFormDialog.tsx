import { useState, type FormEvent } from "react"
import { UploadIcon, XIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { CompanyLogo } from "@/components/CompanyLogo"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { toast } from "@/components/ui/toast"
import { api, errorMessage } from "@/lib/api"
import { formatCnpj, type Company } from "@/lib/types"

const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"]
const PHOTO_MAX = 2 * 1024 * 1024
const NICHE_SUGGESTIONS = ["Tecnologia", "Saúde", "Educação", "Varejo", "Finanças", "Indústria", "Logística", "Marketing", "Serviços", "Construção"]

/** Cadastro e edição de empresa. Sem `company`, cria (e quem cria vira a dona). */
export function CompanyFormDialog({
  company,
  version,
  open,
  onOpenChange,
  onSaved,
}: {
  company: Company | null
  version: number
  open: boolean
  onOpenChange: (open: boolean) => void
  onSaved: (saved: Company) => void
}) {
  const [name, setName] = useState("")
  const [cnpj, setCnpj] = useState("")
  const [niche, setNiche] = useState("")
  const [location, setLocation] = useState("")
  const [website, setWebsite] = useState("")
  const [instagram, setInstagram] = useState("")
  const [description, setDescription] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [removed, setRemoved] = useState(false)
  const [busy, setBusy] = useState(false)
  const [lastOpen, setLastOpen] = useState(false)

  // Preenche o formulário toda vez que o diálogo abre.
  if (open !== lastOpen) {
    setLastOpen(open)
    if (open) {
      setName(company?.name ?? "")
      setCnpj(company?.cnpj ?? "")
      setNiche(company?.niche ?? "")
      setLocation(company?.location ?? "")
      setWebsite(company?.website ?? "")
      setInstagram(company?.instagram ? `@${company.instagram}` : "")
      setDescription(company?.description ?? "")
      setFile(null)
      setPreview(null)
      setRemoved(false)
    }
  }

  function choose(chosen: File | undefined) {
    if (!chosen) return
    if (!PHOTO_TYPES.includes(chosen.type)) {
      toast.add({ title: "Formato não aceito", description: "Use JPEG, PNG ou WebP.", type: "error" })
      return
    }
    if (chosen.size > PHOTO_MAX) {
      toast.add({ title: "Imagem grande demais", description: "O limite é 2 MB.", type: "error" })
      return
    }
    setFile(chosen)
    setRemoved(false)
    setPreview(URL.createObjectURL(chosen))
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    try {
      const data = { name, cnpj, niche, location, website, instagram, description } // vazio em site, Instagram, localização e descrição apaga
      const saved = company ? await api.companies.update(company.id, data) : await api.companies.create(data)
      let photoProblem: string | null = null
      try {
        if (file) await api.companies.uploadPhoto(saved.id, file)
        else if (removed && company?.has_photo) await api.companies.removePhoto(saved.id)
      } catch (error) {
        photoProblem = errorMessage(error)
      }
      if (photoProblem) {
        toast.add({ title: "Empresa salva, mas a logo não foi enviada", description: photoProblem, type: "error" })
      } else {
        toast.add({ title: company ? "Empresa atualizada" : "Empresa cadastrada", type: "success" })
      }
      onOpenChange(false)
      onSaved(saved)
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    } finally {
      setBusy(false)
    }
  }

  const hasLogo = !!preview || (!!company?.has_photo && !removed)

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92svh] overflow-y-auto sm:max-w-xl">
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <DialogHeader>
            <DialogTitle>{company ? "Editar empresa" : "Cadastrar empresa"}</DialogTitle>
            <DialogDescription>
              {company ? "Atualize os dados da empresa." : "Você será a dona da empresa e poderá convidar a sua equipe."}
            </DialogDescription>
          </DialogHeader>
          <FieldGroup>
            <Field>
              <FieldLabel>Logo (opcional)</FieldLabel>
              <div className="flex items-center gap-3">
                {preview ? (
                  <img src={preview} alt="" className="size-16 rounded-xl object-cover" />
                ) : company && hasLogo ? (
                  <CompanyLogo company={company} version={version} className="size-16" />
                ) : (
                  <CompanyLogo company={{ id: 0, has_photo: false }} className="size-16" />
                )}
                <label className="inline-flex">
                  <input type="file" accept={PHOTO_TYPES.join(",")} className="sr-only" onChange={(e) => choose(e.target.files?.[0])} />
                  <span className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg border px-3 text-sm font-medium hover:bg-muted">
                    <UploadIcon className="size-4" />
                    {hasLogo ? "Trocar" : "Enviar logo"}
                  </span>
                </label>
                {hasLogo && (
                  <Button type="button" variant="ghost" size="sm" onClick={() => { setFile(null); setPreview(null); setRemoved(true) }}>
                    <XIcon data-icon="inline-start" />
                    Remover
                  </Button>
                )}
              </div>
              <FieldDescription>JPEG, PNG ou WebP, até 2 MB.</FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="company-name">Nome *</FieldLabel>
              <Input id="company-name" required value={name} onChange={(e) => setName(e.target.value)} />
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="company-cnpj">CNPJ *</FieldLabel>
                <Input
                  id="company-cnpj"
                  required
                  inputMode="numeric"
                  maxLength={18}
                  placeholder="00.000.000/0000-00"
                  value={cnpj.length === 14 ? formatCnpj(cnpj) : cnpj}
                  onChange={(e) => setCnpj(e.target.value.replace(/\D/g, "").slice(0, 14))}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="company-niche">Nicho *</FieldLabel>
                <Input id="company-niche" required list="company-niches" placeholder="Ex.: Tecnologia" value={niche} onChange={(e) => setNiche(e.target.value)} />
                <datalist id="company-niches">
                  {NICHE_SUGGESTIONS.map((n) => (
                    <option key={n} value={n} />
                  ))}
                </datalist>
              </Field>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="company-location">Cidade / UF</FieldLabel>
                <Input id="company-location" placeholder="São Paulo / SP" value={location} onChange={(e) => setLocation(e.target.value)} />
              </Field>
              <Field>
                <FieldLabel htmlFor="company-website">Site (opcional)</FieldLabel>
                <Input id="company-website" type="url" placeholder="https://suaempresa.com.br" value={website} onChange={(e) => setWebsite(e.target.value)} />
              </Field>
            </div>
            <Field>
              <FieldLabel htmlFor="company-instagram">Instagram (opcional)</FieldLabel>
              <Input id="company-instagram" placeholder="@suaempresa" value={instagram} onChange={(e) => setInstagram(e.target.value)} />
              <FieldDescription>Pode colar o @ ou o link do perfil.</FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="company-description">Sobre a empresa</FieldLabel>
              <Textarea id="company-description" rows={4} value={description} onChange={(e) => setDescription(e.target.value)} />
            </Field>
          </FieldGroup>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancelar</Button>
            <Button type="submit" disabled={busy}>
              {busy && <Spinner data-icon="inline-start" />}
              {company ? "Salvar" : "Cadastrar"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
