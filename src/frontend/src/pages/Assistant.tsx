import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react"
import { FileTextIcon, MicIcon, MoreHorizontalIcon, PaperclipIcon, PencilIcon, PlusIcon, SendIcon, SparkleIcon, Trash2Icon, XIcon } from "lucide-react"
import { cn } from "cn"
import { Markdown } from "@/components/Markdown"
import { PageHeader } from "@/components/PageHeader"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { toast } from "@/components/ui/toast"
import { api, errorMessage } from "@/lib/api"
import type { AssistantFile, AssistantMessage, Conversation } from "@/lib/types"

const ACCEPT =
  ".pdf,.docx,image/jpeg,image/png,image/webp,image/gif,audio/webm,audio/ogg,audio/wav,audio/mpeg,audio/mp4,audio/flac,.mp3,.m4a,.wav,.ogg,.webm,.flac"
const MAX_RECORD_SECONDS = 300
const RECORD_TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"]
const TOOL_LABEL: Record<string, string> = {
  search_memory: "Procurando na memória da conversa…",
  read_file: "Lendo o arquivo…",
}

function clock(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`
}

/** Uma troca na tela: a mensagem da pessoa e a resposta (ou o estado enquanto a IA trabalha). */
type Item = {
  key: string
  user: string
  files: AssistantFile[]
  assistant?: string
  status?: string
  failed?: boolean
}

function toItem(m: AssistantMessage): Item {
  return { key: `m${m.id}`, user: m.user, files: m.files, assistant: m.assistant }
}

/** O texto da troca guarda "[arquivo: nome]" para o histórico; na tela o anexo aparece como cartão. */
function withoutMarker(text: string, files: AssistantFile[]): string {
  return files.length === 0 ? text : text.replace(/\n?\[(arquivo|imagem|áudio): [^\]]*\]\s*$/u, "").trim()
}

function FileChip({ file }: { file: AssistantFile }) {
  if (file.id === 0) {
    // anexo que ainda está sendo enviado: ainda não existe no servidor
    return (
      <span className="inline-flex w-fit max-w-full items-center gap-2 rounded-lg border bg-background/60 px-2.5 py-1.5 text-xs">
        {file.type === "audio" ? <MicIcon className="size-3.5 shrink-0" /> : <FileTextIcon className="size-3.5 shrink-0" />}
        <span className="truncate">{file.name}</span>
      </span>
    )
  }
  if (file.type === "audio") {
    return <audio controls preload="none" src={api.assistant.fileUrl(file.id)} aria-label={file.name} className="h-9 max-w-full" />
  }
  if (file.type === "image") {
    return (
      <a href={api.assistant.fileUrl(file.id)} target="_blank" rel="noreferrer" className="block w-fit">
        <img
          src={api.assistant.fileUrl(file.id)}
          alt={file.name}
          className="max-h-48 max-w-full rounded-lg border object-cover"
        />
      </a>
    )
  }
  return (
    <span className="inline-flex w-fit max-w-full items-center gap-2 rounded-lg border bg-background/60 px-2.5 py-1.5 text-xs">
      <FileTextIcon className="size-3.5 shrink-0" />
      <span className="truncate">{file.name}</span>
    </span>
  )
}

function Bubble({ item }: { item: Item }) {
  const user = withoutMarker(item.user, item.files)
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col items-end gap-1.5">
        {item.files.map((f) => (
          <FileChip key={f.id} file={f} />
        ))}
        {user && (
          <p className="max-w-[85%] rounded-2xl rounded-br-sm bg-primary px-3.5 py-2 text-sm whitespace-pre-wrap text-primary-foreground">
            {user}
          </p>
        )}
      </div>
      <div className="flex items-start gap-2.5">
        <span className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-muted">
          <SparkleIcon className="size-3.5" />
        </span>
        {item.assistant ? (
          <div className={cn("min-w-0 max-w-[85%]", item.failed && "text-destructive")}>
            {item.failed ? <p className="text-sm leading-relaxed">{item.assistant}</p> : <Markdown text={item.assistant} />}
          </div>
        ) : (
          <p className="flex items-center gap-2 pt-1 text-sm text-muted-foreground">
            <Spinner className="size-3.5" />
            {item.status ?? "Pensando…"}
          </p>
        )}
      </div>
    </div>
  )
}

function RenameDialog({ conversation, onClose, onDone }: { conversation: Conversation | null; onClose: () => void; onDone: (c: Conversation) => void }) {
  const [name, setName] = useState("")
  const [busy, setBusy] = useState(false)
  useEffect(() => setName(conversation?.name ?? ""), [conversation])

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!conversation) return
    setBusy(true)
    try {
      onDone(await api.assistant.rename(conversation.id, name))
      onClose()
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={conversation !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-sm">
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <DialogHeader>
            <DialogTitle>Renomear conversa</DialogTitle>
            <DialogDescription>O nome aparece na lista de conversas.</DialogDescription>
          </DialogHeader>
          <Input autoFocus required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} aria-label="Nome da conversa" />
          <DialogFooter>
            <Button type="submit" disabled={busy || !name.trim()}>
              {busy && <Spinner data-icon="inline-start" />}
              Salvar
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export default function Assistant() {
  const [conversations, setConversations] = useState<Conversation[] | null>(null)
  const [selected, setSelected] = useState<number | null>(null)
  const [items, setItems] = useState<Item[] | null>(null)
  const [text, setText] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [renaming, setRenaming] = useState<Conversation | null>(null)
  const [deleting, setDeleting] = useState<Conversation | null>(null)
  const bottom = useRef<HTMLDivElement>(null)
  const picker = useRef<HTMLInputElement>(null)
  const abort = useRef<AbortController | null>(null)
  const [recording, setRecording] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const recorder = useRef<MediaRecorder | null>(null)
  const timer = useRef<number | null>(null)
  const keep = useRef(true) // false: a gravação foi cancelada e não vira anexo
  const sendAfter = useRef(false) // true: ao parar, a gravação já é enviada (como no WhatsApp)
  const sendRef = useRef<(event?: FormEvent, audio?: File) => Promise<void>>(async () => {})
  const meter = useRef<{ context: AudioContext; timer: number } | null>(null)
  const [levels, setLevels] = useState<number[]>([])

  const releaseMic = useCallback(() => {
    if (timer.current !== null) window.clearInterval(timer.current)
    timer.current = null
    if (meter.current) {
      window.clearInterval(meter.current.timer)
      void meter.current.context.close().catch(() => undefined)
      meter.current = null
    }
    setLevels([])
    recorder.current?.stream.getTracks().forEach((t) => t.stop())
    recorder.current = null
    setRecording(false)
    setSeconds(0)
  }, [])

  const stopRecording = useCallback((save: boolean, thenSend = false) => {
    keep.current = save
    sendAfter.current = save && thenSend
    if (recorder.current?.state === "recording") recorder.current.stop()
    else releaseMic()
  }, [releaseMic])

  useEffect(() => {
    if (recording && seconds >= MAX_RECORD_SECONDS) stopRecording(true, true)
  }, [recording, seconds, stopRecording])

  async function startRecording() {
    if (recording || busy) return
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      toast.add({ title: "Gravação indisponível", description: "Este navegador não grava áudio. Envie um arquivo de áudio.", type: "error" })
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const mimeType = RECORD_TYPES.find((t) => MediaRecorder.isTypeSupported(t))
      const media = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
      const chunks: Blob[] = []
      media.ondataavailable = (e) => e.data.size > 0 && chunks.push(e.data)
      media.onstop = () => {
        const type = media.mimeType || "audio/webm"
        const save = keep.current && chunks.length > 0
        releaseMic()
        if (!save) return
        const ext = type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm"
        const audio = new File(chunks, `voz.${ext}`, { type })
        if (sendAfter.current) void sendRef.current(undefined, audio)
        else setFile(audio)
      }
      keep.current = true
      sendAfter.current = false
      recorder.current = media
      media.start()
      setRecording(true)
      timer.current = window.setInterval(() => setSeconds((s) => s + 1), 1000)
      try {
        // ondas ao vivo: a altura de cada barra é o volume naquele instante
        const context = new AudioContext()
        const analyser = context.createAnalyser()
        analyser.fftSize = 64
        context.createMediaStreamSource(stream).connect(analyser)
        const data = new Uint8Array(analyser.frequencyBinCount)
        const tick = window.setInterval(() => {
          analyser.getByteFrequencyData(data)
          const level = data.reduce((sum, v) => sum + v, 0) / data.length / 255
          setLevels((list) => [...list.slice(-39), Math.min(1, level * 2.5)])
        }, 100)
        meter.current = { context, timer: tick }
      } catch {
        // sem as ondas, a gravação segue normal
      }
    } catch {
      toast.add({ title: "Sem acesso ao microfone", description: "Libere o microfone no navegador para gravar.", type: "error" })
    }
  }

  useEffect(() => {
    api.assistant
      .conversations()
      .then((list) => {
        setConversations(list)
        setSelected(list[0]?.id ?? null)
      })
      .catch((error) => {
        setConversations([])
        toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
      })
    return () => {
      abort.current?.abort()
      stopRecording(false)
    }
  }, [stopRecording])

  useEffect(() => {
    abort.current?.abort()
    stopRecording(false)
    setBusy(false)
    setFile(null)
    setItems(null)
    if (selected === null) return
    let current = true
    api.assistant
      .messages(selected)
      .then((list) => current && setItems(list.map(toItem)))
      .catch((error) => {
        if (current) toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
      })
    return () => {
      current = false
    }
  }, [selected, stopRecording])

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" })
  }, [items])

  async function newConversation() {
    try {
      const created = await api.assistant.create()
      setConversations((list) => [created, ...(list ?? [])])
      setSelected(created.id)
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    }
  }

  async function confirmDelete() {
    if (!deleting) return
    const target = deleting
    setDeleting(null)
    try {
      await api.assistant.remove(target.id)
      const rest = (conversations ?? []).filter((c) => c.id !== target.id)
      setConversations(rest)
      if (selected === target.id) setSelected(rest[0]?.id ?? null)
      toast.add({ title: "Conversa apagada", type: "success" })
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    }
  }

  async function send(event?: FormEvent, audio?: File) {
    event?.preventDefault()
    const message = text.trim()
    const attached = audio ?? file
    if (busy || selected === null || (!message && !attached)) return
    const key = `n${Date.now()}`
    const controller = new AbortController()
    abort.current = controller
    setText("")
    setFile(null)
    setBusy(true)
    const patch = (change: Partial<Item>) =>
      setItems((list) => (list ?? []).map((i) => (i.key === key ? { ...i, ...change } : i)))
    const sending: AssistantFile[] = attached
      ? [{ id: 0, name: attached.name, type: attached.type.startsWith("audio/") ? "audio" : attached.type.startsWith("image/") ? "image" : "file" }]
      : []
    setItems((list) => [...(list ?? []), { key, user: message, files: sending, status: "Pensando…" }])
    try {
      await api.assistant.send(
        selected,
        message,
        attached,
        (e) => {
          if (controller.signal.aborted) return
          if (e.type === "tool") patch({ status: TOOL_LABEL[e.name] ?? "Consultando…" })
          if (e.type === "renamed") {
            setConversations((list) => (list ?? []).map((c) => (c.id === e.id ? { ...c, name: e.name } : c)))
          }
          if (e.type === "answer") {
            patch({
              assistant: e.text,
              files: e.file ? [e.file] : [],
              ...(e.transcript ? { user: [message, e.transcript].filter(Boolean).join("\n") } : {}),
              status: undefined,
            })
          }
        },
        controller.signal,
      )
    } catch (error) {
      if (controller.signal.aborted) return
      patch({ assistant: errorMessage(error), failed: true, status: undefined })
    } finally {
      if (abort.current === controller) setBusy(false)
    }
  }

  useEffect(() => {
    sendRef.current = send
  })

  function handleKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault()
      void send()
    }
  }

  const empty = conversations !== null && conversations.length === 0

  return (
    <>
      <PageHeader
        title="Assistente"
        description="Converse sobre carreira, currículo e candidaturas. Anexe um PDF, um DOCX, uma imagem ou um áudio, ou grave uma mensagem de voz."
        actions={
          <Button onClick={newConversation}>
            <PlusIcon data-icon="inline-start" />
            Nova conversa
          </Button>
        }
      />

      {conversations === null ? (
        <Skeleton className="h-[60svh]" />
      ) : empty ? (
        <Empty>
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <SparkleIcon />
            </EmptyMedia>
            <EmptyTitle>Nenhuma conversa ainda</EmptyTitle>
            <EmptyDescription>Comece uma conversa para pedir ajuda com o seu currículo ou a sua busca de vagas.</EmptyDescription>
          </EmptyHeader>
          <Button onClick={newConversation}>
            <PlusIcon data-icon="inline-start" />
            Nova conversa
          </Button>
        </Empty>
      ) : (
        <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[16rem_1fr]">
          <nav aria-label="Conversas" className="flex max-h-48 flex-col gap-1 overflow-y-auto rounded-xl border bg-card p-2 lg:max-h-[68svh]">
            {conversations.map((c) => (
              <div
                key={c.id}
                className={cn(
                  "group flex items-center gap-1 rounded-lg pr-1 text-sm hover:bg-muted",
                  selected === c.id && "bg-muted font-medium",
                )}
              >
                <button type="button" onClick={() => setSelected(c.id)} className="min-w-0 flex-1 truncate px-2.5 py-2 text-left">
                  {c.name}
                </button>
                <DropdownMenu>
                  <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" aria-label={`Opções de ${c.name}`} />}>
                    <MoreHorizontalIcon />
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem onClick={() => setRenaming(c)}>
                      <PencilIcon />
                      Renomear
                    </DropdownMenuItem>
                    <DropdownMenuItem variant="destructive" onClick={() => setDeleting(c)}>
                      <Trash2Icon />
                      Apagar
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </div>
            ))}
          </nav>

          <section className="flex min-h-[60svh] flex-col rounded-xl border bg-card lg:h-[68svh]">
            <div className="flex flex-1 flex-col gap-6 overflow-y-auto p-4" aria-live="polite">
              {items === null ? (
                <Skeleton className="h-24" />
              ) : items.length === 0 ? (
                <p className="m-auto max-w-sm text-center text-sm text-muted-foreground">
                  Escreva abaixo para começar. Eu lembro do que conversamos neste chat.
                </p>
              ) : (
                items.map((item) => <Bubble key={item.key} item={item} />)
              )}
              <div ref={bottom} />
            </div>

            <form onSubmit={send} className="flex flex-col gap-2 border-t p-3">
              {file && (
                <span className="inline-flex w-fit max-w-full items-center gap-2 rounded-lg border px-2.5 py-1 text-xs">
                  {file.type.startsWith("audio/") ? <MicIcon className="size-3.5 shrink-0" /> : <FileTextIcon className="size-3.5 shrink-0" />}
                  <span className="truncate">{file.name}</span>
                  <button type="button" onClick={() => setFile(null)} aria-label="Remover anexo">
                    <XIcon className="size-3.5" />
                  </button>
                </span>
              )}
              {recording ? (
                <div className="flex items-center gap-2" role="status" aria-label="Gravando áudio">
                  <Button type="button" variant="outline" size="icon" aria-label="Cancelar gravação" onClick={() => stopRecording(false)}>
                    <Trash2Icon />
                  </Button>
                  <div className="flex h-9 min-w-0 flex-1 items-center gap-3 rounded-lg border px-3">
                    <span className="size-2.5 shrink-0 animate-pulse rounded-full bg-destructive" />
                    <span className="text-sm tabular-nums">{clock(seconds)}</span>
                    <div className="flex h-6 min-w-0 flex-1 items-center justify-end gap-0.5 overflow-hidden" aria-hidden>
                      {levels.map((level, i) => (
                        <span key={i} className="w-1 shrink-0 rounded-full bg-primary/70" style={{ height: `${Math.max(12, level * 100)}%` }} />
                      ))}
                    </div>
                  </div>
                  <Button type="button" size="icon" aria-label="Enviar áudio" onClick={() => stopRecording(true, true)}>
                    <SendIcon />
                  </Button>
                </div>
              ) : (
                <div className="flex items-end gap-2">
                  <input
                    ref={picker}
                    type="file"
                    accept={ACCEPT}
                    className="hidden"
                    onChange={(e) => {
                      setFile(e.target.files?.[0] ?? null)
                      e.target.value = ""
                    }}
                  />
                  <Button type="button" variant="outline" size="icon" aria-label="Anexar arquivo (PDF, DOCX, imagem ou áudio)" disabled={busy} onClick={() => picker.current?.click()}>
                    <PaperclipIcon />
                  </Button>
                  <Textarea
                    rows={1}
                    maxLength={4000}
                    placeholder="Escreva sua mensagem"
                    aria-label="Mensagem"
                    className="max-h-40 min-h-9 flex-1 resize-none"
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    onKeyDown={handleKey}
                  />
                  {text.trim() || file || busy ? (
                    <Button type="submit" size="icon" aria-label="Enviar" disabled={busy}>
                      {busy ? <Spinner /> : <SendIcon />}
                    </Button>
                  ) : (
                    <Button type="button" size="icon" aria-label="Gravar mensagem de voz" onClick={startRecording}>
                      <MicIcon />
                    </Button>
                  )}
                </div>
              )}
            </form>
          </section>
        </div>
      )}

      <RenameDialog
        conversation={renaming}
        onClose={() => setRenaming(null)}
        onDone={(c) => setConversations((list) => (list ?? []).map((i) => (i.id === c.id ? c : i)))}
      />
      <AlertDialog open={deleting !== null} onOpenChange={(open) => !open && setDeleting(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Apagar a conversa?</AlertDialogTitle>
            <AlertDialogDescription>
              {deleting ? `"${deleting.name}"` : ""} e os arquivos anexados serão apagados, e o assistente deixa de lembrar dela.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancelar</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={confirmDelete}>
              Apagar
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
