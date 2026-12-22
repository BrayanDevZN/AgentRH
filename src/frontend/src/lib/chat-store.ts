import { useSyncExternalStore } from "react"
import type { AssistantFile, AssistantPermission, AssistantQuestion, AssistantResume } from "@/lib/types"

/** O estado das conversas do assistente fica fora da tela: trocar de conversa ou de seção não interrompe o envio, e ao
 * voltar a conversa está como a pessoa deixou. Vale enquanto a aba estiver aberta. */

/** Uma troca na tela: a mensagem da pessoa e a resposta (ou o estado enquanto a IA trabalha). */
export type Item = {
  key: string
  user: string
  files: AssistantFile[]
  resumes?: AssistantResume[]
  assistant?: string
  status?: string
  failed?: boolean
}

export type Chat = {
  items: Item[] | null
  live: boolean // já houve envio nesta aba: o que está aqui é mais novo que o do servidor (que grava em segundo plano)
  busy: boolean
  deciding: boolean
  permissions: AssistantPermission[]
  questions: AssistantQuestion[]
  answered?: AssistantResume[] // os cartões da última resposta, para atualizar a prévia aberta
  name?: string // nome dado pela IA à conversa
  controller?: AbortController
}

export const EMPTY_CHAT: Chat = { items: null, live: false, busy: false, deciding: false, permissions: [], questions: [] }

let chats: ReadonlyMap<number, Chat> = new Map()
const listeners = new Set<() => void>()
let last: number | null = null

function publish(next: ReadonlyMap<number, Chat>) {
  chats = next
  listeners.forEach((listener) => listener())
}

export function getChat(id: number): Chat {
  return chats.get(id) ?? EMPTY_CHAT
}

export function patchChat(id: number, change: Partial<Chat> | ((chat: Chat) => Partial<Chat>)) {
  const chat = getChat(id)
  publish(new Map(chats).set(id, { ...chat, ...(typeof change === "function" ? change(chat) : change) }))
}

/** Conversa apagada: cancela o envio em andamento e esquece. */
export function dropChat(id: number) {
  getChat(id).controller?.abort()
  const next = new Map(chats)
  next.delete(id)
  publish(next)
}

export const lastChat = () => last
export const rememberChat = (id: number) => {
  last = id
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

export function useChats() {
  return useSyncExternalStore(subscribe, () => chats)
}
