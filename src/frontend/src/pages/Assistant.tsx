import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react"
import { useLocation, useNavigate } from "react-router-dom"
import { FileTextIcon, MicIcon, MoreHorizontalIcon, PaperclipIcon, PencilIcon, PlusIcon, SendIcon, SparkleIcon, Trash2Icon, XIcon } from "lucide-react"
import { cn } from "cn"
import { Markdown } from "@/components/Markdown"
import { PageCard } from "@/components/PageCard"
import { PageHeader } from "@/components/PageHeader"
import { ANSWERS_MARK, QuestionCard } from "@/components/QuestionCard"
import { VacancyCard } from "@/components/VacancyCard"
import { ResumeCard, ResumePanel } from "@/components/ResumePanel"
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
import { dropChat, EMPTY_CHAT, getChat, lastChat, patchChat, rememberChat, useChats, type Item } from "@/lib/chat-store"
import type { AssistantFile, AssistantMessage, AssistantResume, Conversation } from "@/lib/types"

const ACCEPT =
  ".pdf,.docx,image/jpeg,image/png,image/webp,image/gif,audio/webm,audio/ogg,audio/wav,audio/mpeg,audio/mp4,audio/flac,.mp3,.m4a,.wav,.ogg,.webm,.flac"
const MAX_RECORD_SECONDS = 300
const RECORD_TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"]
const TOOL_LABEL: Record<string, string> = {
  search_memory: "Procurando na memória da conversa…",
  read_file: "Lendo o arquivo…",
  resume_agent: "Trabalhando no currículo…",
  vacancy_agent: "Trabalhando nas vagas…",
  app_help: "Consultando o manual…",
  read_previous_results: "Relembrando os resultados…",
  application_agent: "Vendo suas candidaturas…",
}

function clock(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`
}

function toItem(m: AssistantMessage): Item {
  return { key: `m${m.id}`, user: m.user, files: m.files, resumes: m.resumes, assistant: m.assistant }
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

function Bubble({ item, onOpen }: { item: Item; onOpen: (r: AssistantResume) => void }) {
  const user = withoutMarker(item.user, item.files)
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col items-end gap-1.5">
        {item.files.map((f) => (
          <FileChip key={f.id} file={f} />
        ))}
        {user.startsWith(ANSWERS_MARK) ? (
          <p className="rounded-full border bg-muted px-3 py-1.5 text-xs text-muted-foreground">Questionário enviado</p>
        ) : user && (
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
            {item.resumes?.map((r) => (
              <div key={`${r.kind ?? "resume"}-${r.id}`} className="mt-2">
                {r.kind === "page" && r.path ? (
                  <PageCard title={r.title} path={r.path} />
                ) : r.kind === "vacancy" ? (
                  <VacancyCard id={r.id} title={r.title} />
                ) : (
                  <ResumeCard resume={r} onOpen={onOpen} />
                )}
              </div>
            ))}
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
  const location = useLocation()
  const navigate = useNavigate()
  // mensagem digitada na home: vai numa conversa nova
  const fromHome = useRef((location.state as { prompt?: string } | null)?.prompt?.trim() || null)
  const homeChat = useRef<number | null>(null)
  const chats = useChats()
  const chat = (selected === null ? undefined : chats.get(selected)) ?? EMPTY_CHAT
  const { items, busy, deciding, permissions, questions, answered } = chat
  const [text, setText] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<AssistantResume | null>(null)
  const [renaming, setRenaming] = useState<Conversation | null>(null)
  const [deleting, setDeleting] = useState<Conversation | null>(null)
  const bottom = useRef<HTMLDivElement>(null)
  const picker = useRef<HTMLInputElement>(null)
  const [recording, setRecording] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const recorder = useRef<MediaRecorder | null>(null)
  const timer = useRef<number | null>(null)
  const keep = useRef(true) // false: a gravação foi cancelada e não vira anexo
  const sendAfter = useRef(false) // true: ao parar, a gravação já é enviada (como no WhatsApp)
  const sendRef = useRef<(event?: FormEvent, audio?: File, answers?: string) => Promise<void>>(async () => {})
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
      .then(async (list) => {
        if (!fromHome.current) {
          setConversations(list)
          setSelected(list.find((c) => c.id === lastChat())?.id ?? list[0]?.id ?? null)
          return
        }
        if (homeChat.current !== null) return // já está sendo criada
        homeChat.current = 0
        navigate(".", { replace: true, state: null }) // recarregar a página não reenvia
        const created = await api.assistant.create()
        homeChat.current = created.id
        setConversations([created, ...list])
        setSelected(created.id)
      })
      .catch((error) => {
        setConversations([])
        toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
      })
    return () => stopRecording(false) // o envio em andamento continua
  }, [stopRecording])

  useEffect(() => {
    stopRecording(false)
    setFile(null)
    setPreview(null)
    if (selected === null) return
    const id = selected
    rememberChat(id)
    const cached = getChat(id)
    if (cached.busy || cached.deciding) return
    if (!cached.live) {
      api.assistant
        .messages(id)
        .then((list) => !getChat(id).live && patchChat(id, { items: list.map(toItem) }))
        .catch((error) => {
          if (!getChat(id).live) patchChat(id, { items: [] })
          toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
        })
    }
    api.assistant
      .permissions(id)
      .then((waiting) => !getChat(id).busy && patchChat(id, { permissions: waiting }))
      .catch(() => undefined) // o erro da conversa já aparece na carga das mensagens
    api.assistant
      .form(id)
      .then((waiting) => !getChat(id).busy && patchChat(id, { questions: waiting }))
      .catch(() => undefined)
  }, [selected, stopRecording])

  // a prévia aberta de um currículo que acabou de mudar é recarregada
  useEffect(() => {
    if (answered) setPreview((open) => answered.find((r) => !r.kind && r.id === open?.id) ?? open)
  }, [answered])

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" })
  }, [items, permissions, questions])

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
      dropChat(target.id)
      const rest = (conversations ?? []).filter((c) => c.id !== target.id)
      setConversations(rest)
      if (selected === target.id) setSelected(rest[0]?.id ?? null)
      toast.add({ title: "Conversa apagada", type: "success" })
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
    }
  }

  // `answers`: as respostas do cartão de perguntas, enviadas sem mexer no que está digitado
  async function send(event?: FormEvent, audio?: File, answers?: string) {
    event?.preventDefault()
    const message = answers ?? text.trim()
    const attached = answers === undefined ? (audio ?? file) : null
    if (selected === null || (!message && !attached)) return
    const id = selected // a resposta vai para esta conversa, mesmo que a pessoa troque de tela
    const current = getChat(id)
    if (current.busy || current.items === null) return
    const key = `n${Date.now()}`
    const controller = new AbortController()
    if (answers === undefined) {
      setText("")
      setFile(null)
    }
    const patch = (change: Partial<Item>) =>
      patchChat(id, (c) => ({ items: (c.items ?? []).map((i) => (i.key === key ? { ...i, ...change } : i)) }))
    const sending: AssistantFile[] = attached
      ? [{ id: 0, name: attached.name, type: attached.type.startsWith("audio/") ? "audio" : attached.type.startsWith("image/") ? "image" : "file" }]
      : []
    patchChat(id, (c) => ({
      items: [...(c.items ?? []), { key, user: message, files: sending, status: "Pensando…" }],
      live: true,
      busy: true,
      permissions: [],
      questions: [],
      controller,
    }))
    try {
      await api.assistant.send(
        id,
        message,
        attached,
        (e) => {
          if (controller.signal.aborted) return
          if (e.type === "tool") patch({ status: TOOL_LABEL[e.name] ?? "Consultando…" })
          if (e.type === "renamed") patchChat(e.id, { name: e.name })
          if (e.type === "answer") {
            patchChat(id, { permissions: e.permissions ?? [], questions: e.form ?? [], answered: e.resumes })
            patch({
              resumes: e.resumes,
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
      if (!controller.signal.aborted) patchChat(id, { busy: false, controller: undefined })
    }
  }

  async function decide(permissionId: string | null, allow: boolean) {
    if (selected === null) return
    const id = selected
    if (getChat(id).deciding) return
    patchChat(id, { deciding: true, live: true })
    try {
      const { permissions: waiting, ...done } = await api.assistant.decide(id, permissionId, allow)
      patchChat(id, (c) => ({
        items: [...(c.items ?? []), { key: `p${Date.now()}`, files: [], ...done }],
        answered: done.resumes,
        permissions: waiting,
      }))
    } catch (error) {
      toast.add({ title: "Erro", description: errorMessage(error), type: "error" })
      patchChat(id, { permissions: [] })
    } finally {
      patchChat(id, { deciding: false })
    }
  }

  useEffect(() => {
    sendRef.current = send
  })

  // só envia depois que a conversa nova terminou de carregar, senão a carga apaga a mensagem da tela
  useEffect(() => {
    const prompt = fromHome.current
    if (!prompt || selected === null || selected !== homeChat.current || items === null) return
    fromHome.current = null
    void sendRef.current(undefined, undefined, prompt)
  }, [selected, items])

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
        <div
          className={cn(
            "grid min-h-0 flex-1 gap-4",
            preview ? "lg:grid-cols-[14rem_minmax(0,1fr)_minmax(0,1fr)]" : "lg:grid-cols-[16rem_1fr]",
          )}
        >
          <nav aria-label="Conversas" className="flex max-h-48 flex-col gap-1 overflow-y-auto rounded-xl border bg-card p-2 lg:max-h-[68svh]">
            {conversations.map((c) => (
              <div
                key={c.id}
                className={cn(
                  "group flex items-center gap-1 rounded-lg pr-1 text-sm hover:bg-muted",
                  selected === c.id && "bg-muted font-medium",
                )}
              >
                <button type="button" onClick={() => setSelected(c.id)} className="flex min-w-0 flex-1 items-center gap-2 px-2.5 py-2 text-left">
                  <span className="truncate">{chats.get(c.id)?.name ?? c.name}</span>
                  {chats.get(c.id)?.busy && <Spinner className="shrink-0" aria-label="Respondendo" />}
                </button>
                <DropdownMenu>
                  <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" aria-label={`Opções de ${chats.get(c.id)?.name ?? c.name}`} />}>
                    <MoreHorizontalIcon />
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem onClick={() => setRenaming({ ...c, name: chats.get(c.id)?.name ?? c.name })}>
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
                items.map((item) => <Bubble key={item.key} item={item} onOpen={(r) => setPreview({ ...r })} />)
              )}
              {permissions.map((p) => (
                <div key={p.id} role="group" aria-label="Pedido de permissão" className="ml-9 flex max-w-md flex-col gap-3 rounded-xl border bg-background p-4">
                  <p className="text-sm font-medium">O assistente quer sua permissão</p>
                  <p className="text-sm text-muted-foreground">{p.message}</p>
                  <div className="flex justify-end gap-2">
                    <Button type="button" variant="outline" size="sm" disabled={deciding} onClick={() => decide(p.id, false)}>
                      Não permitir
                    </Button>
                    <Button type="button" size="sm" disabled={deciding} onClick={() => decide(p.id, true)}>
                      Permitir
                    </Button>
                  </div>
                </div>
              ))}
              {permissions.length > 1 && (
                <div className="ml-9 flex max-w-md justify-end gap-2">
                  <Button type="button" variant="outline" size="sm" disabled={deciding} onClick={() => decide(null, false)}>
                    Recusar todos
                  </Button>
                  <Button type="button" size="sm" disabled={deciding} onClick={() => decide(null, true)}>
                    {deciding && <Spinner data-icon="inline-start" />}
                    Permitir todos
                  </Button>
                </div>
              )}
              {questions.length > 0 && !busy && (
                <QuestionCard
                  key={questions.map((q) => q.question).join("|")}
                  questions={questions}
                  onSubmit={(answers) => void send(undefined, undefined, answers)}
                  onClose={() => selected !== null && patchChat(selected, { questions: [] })}
                />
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
                    <Button type="submit" size="icon" aria-label="Enviar" disabled={busy || deciding}>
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

          {preview && <ResumePanel resume={preview} onClose={() => setPreview(null)} />}
        </div>
      )}

      <RenameDialog
        conversation={renaming}
        onClose={() => setRenaming(null)}
        onDone={(c) => {
          patchChat(c.id, { name: undefined }) // o nome escolhido vale sobre o que a IA deu
          setConversations((list) => (list ?? []).map((i) => (i.id === c.id ? c : i)))
        }}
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
