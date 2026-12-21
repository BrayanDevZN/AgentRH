import { useCallback, useEffect, useRef, useState } from "react"
import { toast } from "@/components/ui/toast"
import { api } from "@/lib/api"
import type { Inbox } from "@/lib/types"

const POLL_MS = 10_000

/** A caixa de avisos, dividida entre o sino e o menu lateral. Aviso que chega com o app aberto vira um toast. */
export function useInbox() {
  const [inbox, setInbox] = useState<Inbox>({ items: [], unread: 0 })
  const [failed, setFailed] = useState(false)
  const newest = useRef<number | null>(null) // null: primeira carga, o que já existia não vira toast

  const load = useCallback(async () => {
    try {
      const next = await api.notifications.inbox()
      const last = newest.current
      if (last !== null) {
        for (const item of next.items.filter((n) => !n.read && n.id > last).reverse()) {
          toast.add({ title: item.title, description: item.message })
        }
      }
      newest.current = next.items.reduce((max, n) => Math.max(max, n.id), last ?? 0)
      setInbox(next)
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

  const markRead = useCallback(
    (ids: number[]) => {
      if (ids.length === 0) return
      setInbox((current) => ({
        items: current.items.map((n) => (ids.includes(n.id) ? { ...n, read: true } : n)),
        unread: Math.max(0, current.unread - ids.length),
      }))
      for (const id of ids) api.notifications.markRead(id).catch(() => void load())
    },
    [load],
  )

  const readAll = useCallback(async () => {
    setInbox((current) => ({ items: current.items.map((n) => ({ ...n, read: true })), unread: 0 }))
    try {
      await api.notifications.markAllRead()
    } catch {
      void load()
    }
  }, [load])

  return { inbox, failed, load, markRead, readAll }
}
