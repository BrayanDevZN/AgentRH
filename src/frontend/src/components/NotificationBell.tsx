import { useCallback, useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { BellIcon, CheckCheckIcon } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Popover, PopoverContent, PopoverHeader, PopoverTitle, PopoverTrigger } from "@/components/ui/popover"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Separator } from "@/components/ui/separator"
import { api } from "@/lib/api"
import { timeAgo } from "@/lib/format"
import type { AppNotification, Inbox } from "@/lib/types"
import { cn } from "cn"

const POLL_MS = 30_000

/** O sino da barra: mostra quantos avisos não foram lidos, abre a lista e leva ao assunto de cada aviso. */
export function NotificationBell() {
  const navigate = useNavigate()
  const [inbox, setInbox] = useState<Inbox>({ items: [], unread: 0 })
  const [open, setOpen] = useState(false)
  const [failed, setFailed] = useState(false)

  const load = useCallback(async () => {
    try {
      setInbox(await api.notifications.inbox())
      setFailed(false)
    } catch {
      setFailed(true) // sem rede ou sessão acabando: tenta de novo no próximo ciclo, sem barulho
    }
  }, [])

  // Busca ao entrar, de tempos em tempos e quando a aba volta ao foco.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load()
    const timer = setInterval(load, POLL_MS)
    const onFocus = () => void load()
    window.addEventListener("focus", onFocus)
    return () => {
      clearInterval(timer)
      window.removeEventListener("focus", onFocus)
    }
  }, [load])

  async function openItem(item: AppNotification) {
    setOpen(false)
    if (!item.read) {
      setInbox((current) => ({
        items: current.items.map((n) => (n.id === item.id ? { ...n, read: true } : n)),
        unread: Math.max(0, current.unread - 1),
      }))
      api.notifications.markRead(item.id).catch(() => void load())
    }
    if (item.link) navigate(item.link)
  }

  async function readAll() {
    setInbox((current) => ({ items: current.items.map((n) => ({ ...n, read: true })), unread: 0 }))
    try {
      await api.notifications.markAllRead()
    } catch {
      void load()
    }
  }

  const label = inbox.unread > 0 ? `Notificações (${inbox.unread} não lidas)` : "Notificações"

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next)
        if (next) void load()
      }}
    >
      <PopoverTrigger render={<Button variant="ghost" size="icon" className="relative" aria-label={label} />}>
        <BellIcon />
        {inbox.unread > 0 && (
          <Badge className="absolute -top-1 -right-1 h-4 min-w-4 justify-center px-1 text-[10px]">
            {inbox.unread > 9 ? "9+" : inbox.unread}
          </Badge>
        )}
      </PopoverTrigger>
      <PopoverContent align="end" className="w-96 max-w-[calc(100vw-2rem)] gap-0 p-0">
        <PopoverHeader className="flex-row items-center justify-between gap-2 p-3">
          <PopoverTitle>Notificações</PopoverTitle>
          <Button type="button" variant="ghost" size="xs" onClick={readAll} disabled={inbox.unread === 0}>
            <CheckCheckIcon data-icon="inline-start" /> Marcar todas como lidas
          </Button>
        </PopoverHeader>
        <Separator />
        {inbox.items.length === 0 ? (
          <p className="p-8 text-center text-sm text-muted-foreground">
            {failed ? "Não foi possível carregar agora." : "Você não tem notificações."}
          </p>
        ) : (
          <ScrollArea className="max-h-96">
            <ul className="flex flex-col">
              {inbox.items.map((item) => (
                <li key={item.id} className="border-b last:border-b-0">
                  <button
                    type="button"
                    onClick={() => openItem(item)}
                    className={cn(
                      "flex w-full items-start gap-3 p-3 text-left transition-colors hover:bg-muted/60 focus-visible:bg-muted/60 focus-visible:outline-none",
                      !item.read && "bg-primary/5",
                    )}
                  >
                    <span
                      aria-hidden="true"
                      className={cn("mt-1.5 size-2 shrink-0 rounded-full", item.read ? "bg-transparent" : "bg-primary")}
                    />
                    <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                      <span className="text-sm font-medium">{item.title}</span>
                      <span className="text-sm text-muted-foreground">{item.message}</span>
                      <span className="text-xs text-muted-foreground/80">{timeAgo(item.created_at)}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </ScrollArea>
        )}
      </PopoverContent>
    </Popover>
  )
}
