// Cliente da API real. Todas as chamadas vão para /api no mesmo domínio do front (o nginx repassa para o back end,
// por isso os cookies HttpOnly de sessão funcionam). Os tokens nunca passam pelo JavaScript.

import type {
  Company, CompanyMember, CompanyPermission, Gender, Inbox, Invitation, RecommendationEvent, Resume, ResumeStatus, SavedResume, AssistantPermission, AssistantQuestion, AssistantResume, SavedSearch, Recommended, Candidate, CandidateDetail, CandidateEvent, VacancyInvite, Role, SignupData, User,
  Vacancy,
  City, ZipAddress, Conversation, AssistantMessage, AssistantEvent,
} from "@/lib/types"

const BASE = "/api"

export class ApiError extends Error {
  status: number

  constructor(message: string, status = 0) {
    super(message)
    this.status = status
  }
}

/** Disparado quando a sessão acabou de vez (o refresh também falhou): o AuthProvider volta para o login. */
export const UNAUTHORIZED_EVENT = "rhhub:unauthorized"

const FALLBACK: Record<number, string> = {
  400: "Confira os dados e tente de novo.",
  401: "Sessão expirada. Entre novamente.",
  403: "Você não tem permissão para isso.",
  404: "Não encontrado.",
  409: "Esse registro já existe.",
  422: "Não foi possível concluir.",
  429: "Muitas tentativas. Aguarde um instante.",
  502: "O servidor está indisponível no momento.",
  503: "O servidor está indisponível no momento.",
}

async function toError(response: Response): Promise<ApiError> {
  let message = ""
  try {
    const body = await response.json()
    if (body && typeof body.message === "string") message = body.message
  } catch {
    // corpo que não é JSON (por exemplo, página de erro do proxy)
  }
  return new ApiError(message || FALLBACK[response.status] || "Algo deu errado. Tente de novo.", response.status)
}

/**
 * ok: o token de acesso foi renovado. expired: o servidor respondeu que a sessão acabou (401/403): só aí a pessoa volta
 * para o login. unavailable: rede, 5xx ou limite de requisições, que não dizem nada sobre a sessão e nunca desligam.
 */
type RefreshResult = "ok" | "expired" | "unavailable"

let refreshing: Promise<RefreshResult> | null = null
let lastOk = Date.now() // última resposta boa da API: serve para saber há quanto tempo a aba ficou parada

async function attemptRefresh(): Promise<RefreshResult> {
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const response = await fetch(`${BASE}/auth/refresh`, { method: "POST", credentials: "include" })
      if (response.ok) {
        lastOk = Date.now()
        return "ok"
      }
      if (response.status === 401 || response.status === 403) return "expired"
    } catch {
      // sem rede agora (ex.: a aba acabou de acordar): tenta mais uma vez
    }
    if (attempt === 0) await new Promise((resolve) => setTimeout(resolve, 800))
  }
  return "unavailable"
}

/** Renova o token de acesso uma vez, mesmo que várias chamadas falhem juntas. */
function refreshSession(): Promise<RefreshResult> {
  refreshing ??= attemptRefresh().finally(() => {
    refreshing = null
  })
  return refreshing
}

/** O token de acesso vale 15 min. Ao voltar para a aba depois de um tempo, renova antes de a primeira chamada falhar. */
export async function keepSessionAlive(maxIdleMs = 10 * 60 * 1000): Promise<RefreshResult> {
  if (Date.now() - lastOk < maxIdleMs) return "ok"
  return refreshSession()
}

type CallOptions = { silent?: boolean } // silent: chamada de fundo (ex.: o sino) nunca derruba a sessão sozinha

async function request(path: string, init: RequestInit = {}, retry = true, options: CallOptions = {}): Promise<Response> {
  let response: Response
  try {
    response = await fetch(`${BASE}${path}`, { credentials: "include", ...init })
  } catch {
    throw new ApiError("Sem conexão com o servidor. Verifique sua internet.")
  }
  if (response.status === 401 && retry && !path.startsWith("/auth/")) {
    const renewed = await refreshSession()
    if (renewed === "ok") return request(path, init, false, options)
    if (renewed === "unavailable") {
      throw new ApiError("Não foi possível confirmar sua sessão agora. Tente de novo em instantes.", 503)
    }
    if (path !== "/users/me" && !options.silent) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
  }
  if (!response.ok) throw await toError(response)
  lastOk = Date.now()
  return response
}

async function call<T = void>(path: string, method = "GET", body?: unknown, options: CallOptions = {}): Promise<T> {
  const init: RequestInit = { method }
  if (body !== undefined) {
    init.headers = { "Content-Type": "application/json" }
    init.body = JSON.stringify(body)
  }
  const response = await request(path, init, true, options)
  if (response.status === 204) return undefined as T
  const text = await response.text()
  return (text ? JSON.parse(text) : undefined) as T
}

function upload<T = void>(path: string, method: string, form: FormData): Promise<T> {
  return request(path, { method, body: form }).then(async (response) => {
    const text = await response.text()
    return (text ? JSON.parse(text) : undefined) as T
  })
}

/** Lê uma resposta em NDJSON, entregando cada evento. Termina no `done`; `error` ou corte no meio viram exceção. */
async function readStream<T extends { type: string; message?: string }>(response: Response, onEvent: (event: T) => void) {
  const reader = response.body!.getReader()
  const decoder = new TextDecoder()
  let buffer = ""
  for (;;) {
    const { done, value } = await reader.read()
    buffer += decoder.decode(value, { stream: !done })
    const lines = buffer.split("\n")
    buffer = lines.pop() ?? ""
    for (const line of lines) {
      if (!line.trim()) continue
      const event = JSON.parse(line) as T
      if (event.type === "error") throw new ApiError(event.message ?? "A busca falhou.")
      onEvent(event)
      if (event.type === "done") return
    }
    if (done) throw new ApiError("A busca foi interrompida. Tente de novo.")
  }
}

export type CompanyInput = {
  name?: string
  cnpj?: string
  niche?: string
  description?: string
  website?: string
  location?: string
  instagram?: string
}

export type VacancyPlaceInput = {
  state: string
  city: string
  neighborhood?: string
  street?: string
  number?: string
  zipCode?: string
  complement?: string
}

export type VacancyInput = {
  companyId?: number // obrigatório ao criar: a vaga pertence a uma empresa
  name: string
  description: string
  requirements?: string
  responsibilities?: string
  preferences?: string // vazio apaga; ausente mantém
  niche?: string // vazio: vale o nicho da empresa
  workModel?: string // presencial, hibrido ou remoto
  location?: VacancyPlaceInput // estado e cidade obrigatórios quando não é remota; remota remove o local
  expiresAt?: string // ISO no futuro; vazio remove o prazo; ausente mantém
  stages?: string[] // a Triagem entra sempre; sem a lista, valem as etapas padrão (ou as atuais, ao editar)
}

type CodeSent = { code?: string } // o código só vem na resposta em ambiente de teste; em produção chega por e-mail

export const api = {
  auth: {
    // GET /users/me (quem está logado); null se não houver sessão
    async me(): Promise<User | null> {
      try {
        return await call<User>("/users/me")
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null
        throw error
      }
    },

    // GET /auth/providers: quais logins externos estão ligados. Falha se o back end não responder um JSON válido.
    providers(): Promise<{ google: boolean }> {
      return call<{ google: boolean }>("/auth/providers")
    },

    // POST /sender/signup-code
    sendSignupCode(name: string, email: string): Promise<CodeSent> {
      return call<CodeSent>("/sender/signup-code", "POST", { name, email })
    },

    // GET /setup/status: true enquanto não existe nenhum administrador (primeiro acesso)
    async setupRequired(): Promise<boolean> {
      const result = await call<{ setup_required: boolean }>("/setup/status")
      return result.setup_required
    },

    // POST /setup/admin: cria o primeiro administrador (já abre a sessão). Responde 409 se já existir um.
    setupAdmin(data: Partial<SignupData>, code: string): Promise<User> {
      return call<User>("/setup/admin", "POST", { ...data, code })
    },

    // POST /users (já abre a sessão)
    signup(data: Partial<SignupData>, code: string): Promise<User> {
      return call<User>("/users", "POST", { ...data, code })
    },

    // POST /auth/login: sem 2FA abre a sessão; com 2FA devolve só o cookie temporário
    async login(email: string, password: string): Promise<{ twoFactor: boolean; user: User | null }> {
      const result = await call<{ auth: boolean | string }>("/auth/login", "POST", { email, password })
      if (result.auth === "required") return { twoFactor: true, user: null }
      return { twoFactor: false, user: await call<User>("/users/me") }
    },

    // POST /auth/2fa/send (usa o cookie temporário do login)
    sendTwoFactorCode(): Promise<CodeSent> {
      return call<CodeSent>("/auth/2fa/send", "POST")
    },

    // POST /auth/2fa/verify
    verifyTwoFactor(code: string): Promise<User> {
      return call<User>("/auth/2fa/verify", "POST", { code })
    },

    // Login e cadastro com Google: o botão sempre aparece. Se não der para entrar, diz o motivo em vez de mandar o
    // navegador para uma página de erro. Ligado, sai do app e volta logado pelo back end.
    // mode "login" só entra quem já tem conta; "signup" cria a conta se ela não existir; "setup" cria o primeiro admin.
    async startGoogleLogin(mode: "login" | "signup" | "setup" = "login"): Promise<void> {
      let google: boolean
      try {
        google = (await api.auth.providers()).google === true
      } catch {
        // sem resposta, resposta que não é JSON (ex.: o front sem BACKEND_URL devolve a própria página) ou erro do proxy
        throw new ApiError("Não foi possível falar com o servidor. Tente de novo em instantes.")
      }
      if (!google) {
        throw new ApiError("O login com Google não está ativado neste servidor. Use seu e-mail e senha.")
      }
      window.location.assign(`/oauth2/authorization/google?mode=${mode}`)
    },

    // POST /auth/logout
    async logout(): Promise<void> {
      try {
        await call("/auth/logout", "POST")
      } catch {
        // sem sessão ou sem rede: o cookie some de qualquer forma quando expira
      }
    },

    // POST /auth/password/reset-code
    sendPasswordResetCode(email: string): Promise<CodeSent> {
      return call<CodeSent>("/auth/password/reset-code", "POST", { email })
    },

    // POST /auth/password/reset
    resetPassword(email: string, code: string, newPassword: string): Promise<void> {
      return call("/auth/password/reset", "POST", { email, code, newPassword })
    },

    // PATCH /auth/password (a troca encerra as sessões: é preciso entrar de novo)
    changePassword(current: string, next: string): Promise<void> {
      return call("/auth/password", "PATCH", { password: current, newPassword: next })
    },
  },

  users: {
    // PATCH /users/me: set em name, age, gender, two_factor ou cpf (o CPF só pode ser preenchido uma vez)
    update(set: "name" | "two_factor" | "age" | "gender" | "cpf", value: boolean | number | string | Gender): Promise<User> {
      return call<User>("/users/me", "PATCH", { set, value })
    },

    // PUT /users/me/profile: completa o cadastro (CPF, idade e gênero juntos). Passo obrigatório da conta do Google.
    completeProfile(data: { cpf: string; age: number; gender: Gender }): Promise<User> {
      return call<User>("/users/me/profile", "PUT", data)
    },

    // DELETE /users/me
    deleteMe(password: string): Promise<void> {
      return call("/users/me", "DELETE", { password })
    },

    // PUT /users/me/photo (JPEG, PNG ou WebP, até 2 MB)
    async uploadPhoto(file: File): Promise<void> {
      const form = new FormData()
      form.append("file", file)
      await upload("/users/me/photo", "PUT", form)
    },

    // DELETE /users/me/photo
    deletePhoto(): Promise<void> {
      return call("/users/me/photo", "DELETE")
    },

    // GET /users/me/photo. O parâmetro v força o navegador a buscar de novo depois de uma troca.
    photoUrl(version: number | string = 0): string {
      return `${BASE}/users/me/photo?v=${version}`
    },
  },

  notifications: {
    // GET /notifications: os avisos mais recentes e quantos ainda não foram lidos
    inbox(): Promise<Inbox> {
      return call<Inbox>("/notifications", "GET", undefined, { silent: true })
    },

    // POST /notifications/{id}/read
    async markRead(id: number): Promise<void> {
      await call(`/notifications/${id}/read`, "POST")
    },

    // POST /notifications/read-all
    markAllRead(): Promise<void> {
      return call("/notifications/read-all", "POST")
    },
  },

  admin: {
    // GET /admin/users
    listUsers(): Promise<User[]> {
      return call<User[]>("/admin/users")
    },

    // PATCH /admin/users/{publicId}/role (rebaixar é só do admin raiz)
    async setRole(publicId: string, role: Role): Promise<void> {
      await call(`/admin/users/${publicId}/role`, "PATCH", { role })
    },

    // DELETE /admin/users/{publicId} (só do admin raiz)
    deleteUser(publicId: string): Promise<void> {
      return call(`/admin/users/${publicId}`, "DELETE")
    },

    // GET /admin/users/{publicId}/photo
    photoUrl(publicId: string): string {
      return `${BASE}/admin/users/${publicId}/photo`
    },
  },

  companies: {
    // GET /companies?q=&niche= (pesquisa por nome, nicho, cidade ou CNPJ)
    search(q = "", niche = ""): Promise<Company[]> {
      const params = new URLSearchParams()
      if (q.trim()) params.set("q", q.trim())
      if (niche) params.set("niche", niche)
      const query = params.toString()
      return call<Company[]>(query ? `/companies?${query}` : "/companies")
    },

    // GET /companies/niches
    niches(): Promise<string[]> {
      return call<string[]>("/companies/niches")
    },

    // GET /companies/mine: as empresas de que sou membro, com as minhas permissões
    mine(): Promise<Company[]> {
      return call<Company[]>("/companies/mine")
    },

    get(id: number): Promise<Company> {
      return call<Company>(`/companies/${id}`)
    },

    // POST /companies: quem cadastra vira a dona
    create(data: CompanyInput): Promise<Company> {
      return call<Company>("/companies", "POST", data)
    },

    // PATCH /companies/{id}: texto vazio em descrição, site e localização apaga o campo
    update(id: number, data: CompanyInput): Promise<Company> {
      return call<Company>(`/companies/${id}`, "PATCH", data)
    },

    // DELETE /companies/{id}: só a dona; leva as vagas e as candidaturas junto
    remove(id: number): Promise<void> {
      return call(`/companies/${id}`, "DELETE")
    },

    async uploadPhoto(id: number, file: File): Promise<void> {
      const form = new FormData()
      form.append("file", file)
      await upload(`/companies/${id}/photo`, "PUT", form)
    },

    removePhoto(id: number): Promise<void> {
      return call(`/companies/${id}/photo`, "DELETE")
    },

    photoUrl(id: number, version: number | string = 0): string {
      return `${BASE}/companies/${id}/photo?v=${version}`
    },

    // ---- equipe ----
    members(id: number): Promise<CompanyMember[]> {
      return call<CompanyMember[]>(`/companies/${id}/members`)
    },

    setPermissions(id: number, userId: string, permissions: CompanyPermission[]): Promise<CompanyMember> {
      return call<CompanyMember>(`/companies/${id}/members/${userId}/permissions`, "PATCH", { permissions })
    },

    removeMember(id: number, userId: string): Promise<void> {
      return call(`/companies/${id}/members/${userId}`, "DELETE")
    },

    // ---- convites ----
    invitations(id: number): Promise<Invitation[]> {
      return call<Invitation[]>(`/companies/${id}/invitations`)
    },

    invite(id: number, email: string, permissions: CompanyPermission[]): Promise<Invitation> {
      return call<Invitation>(`/companies/${id}/invitations`, "POST", { email, permissions })
    },

    cancelInvitation(id: number, invitationId: number): Promise<void> {
      return call(`/companies/${id}/invitations/${invitationId}`, "DELETE")
    },

    // GET /invitations/me: convites para o meu e-mail
    myInvitations(): Promise<Invitation[]> {
      return call<Invitation[]>("/invitations/me")
    },

    acceptInvitation(invitationId: number): Promise<Company> {
      return call<Company>(`/invitations/${invitationId}/accept`, "POST")
    },

    declineInvitation(invitationId: number): Promise<void> {
      return call(`/invitations/${invitationId}/decline`, "POST")
    },
  },

  vacancies: {
    // GET /vacancies (companyId filtra pelas vagas de uma empresa)
    list(companyId?: number): Promise<Vacancy[]> {
      return call<Vacancy[]>(companyId === undefined ? "/vacancies" : `/vacancies?companyId=${companyId}`)
    },

    get(id: number): Promise<Vacancy> {
      return call<Vacancy>(`/vacancies/${id}`)
    },

    // POST /vacancies (só a descrição é obrigatória; requisitos e responsabilidades são opcionais)
    create(data: VacancyInput): Promise<Vacancy> {
      return call<Vacancy>("/vacancies", "POST", data)
    },

    // PATCH /vacancies/{id}. Texto vazio em requisitos ou responsabilidades apaga o campo.
    update(id: number, data: VacancyInput): Promise<Vacancy> {
      return call<Vacancy>(`/vacancies/${id}`, "PATCH", data)
    },

    // PUT /vacancies/{id}/photo (JPEG, PNG ou WebP, até 2 MB)
    async uploadPhoto(id: number, file: File): Promise<void> {
      const form = new FormData()
      form.append("file", file)
      await upload(`/vacancies/${id}/photo`, "PUT", form)
    },

    // DELETE /vacancies/{id}/photo
    removePhoto(id: number): Promise<void> {
      return call(`/vacancies/${id}/photo`, "DELETE")
    },

    // GET /vacancies/{id}/photo. O parâmetro v força buscar de novo depois de uma troca (a foto fica em cache).
    photoUrl(id: number, version: number | string = 0): string {
      return `${BASE}/vacancies/${id}/photo?v=${version}`
    },

    // DELETE /vacancies/{id} (as candidaturas da vaga vão junto)
    remove(id: number): Promise<void> {
      return call(`/vacancies/${id}`, "DELETE")
    },
  },

  assistant: {
    conversations(): Promise<Conversation[]> {
      return call<Conversation[]>("/assistant/conversations")
    },

    create(name?: string): Promise<Conversation> {
      return call<Conversation>("/assistant/conversations", "POST", { name })
    },

    rename(id: number, name: string): Promise<Conversation> {
      return call<Conversation>(`/assistant/conversations/${id}`, "PATCH", { name })
    },

    remove(id: number): Promise<void> {
      return call(`/assistant/conversations/${id}`, "DELETE")
    },

    messages(id: number): Promise<AssistantMessage[]> {
      return call<AssistantMessage[]>(`/assistant/conversations/${id}/messages`)
    },

    // POST /assistant/conversations/{id}/messages (multipart: text e file). Stream NDJSON: tool, renamed, answer, done.
    async send(id: number, text: string, file: File | null, onEvent: (event: AssistantEvent) => void, signal?: AbortSignal): Promise<void> {
      const form = new FormData()
      form.append("text", text)
      if (file) form.append("file", file)
      const response = await request(`/assistant/conversations/${id}/messages`, { method: "POST", body: form, signal })
      await readStream(response, onEvent)
    },

    permissions(id: number): Promise<AssistantPermission[]> {
      return call<AssistantPermission[]>(`/assistant/conversations/${id}/permission`)
    },

    decide(id: number, permissionId: string | null, allow: boolean): Promise<{ user: string; assistant: string; resumes: AssistantResume[]; permissions: AssistantPermission[] }> {
      return call(`/assistant/conversations/${id}/permission`, "POST", { id: permissionId, allow })
    },

    form(id: number): Promise<AssistantQuestion[]> {
      return call<AssistantQuestion[]>(`/assistant/conversations/${id}/form`)
    },

    fileUrl(id: number): string {
      return `${BASE}/assistant/files/${id}`
    },
  },

  locations: {
    // GET /locations/zip/{cep}: rua, bairro, cidade e estado (ViaCEP). 404 se o CEP não existe.
    zip(zipCode: string): Promise<ZipAddress> {
      return call<ZipAddress>(`/locations/zip/${encodeURIComponent(zipCode)}`)
    },

    // GET /locations/cities?q= : cidades do IBGE cujo nome começa com o texto
    cities(q: string): Promise<City[]> {
      return call<City[]>(`/locations/cities?q=${encodeURIComponent(q)}`)
    },
  },

  recommendations: {
    // POST /recommendations (multipart: savedResumeId e applyToAll). A resposta é um stream com um JSON por linha:
    // as vagas aprovadas pela IA chegam em lotes, e cada evento é entregue a onEvent.
    async find(savedResumeId: number, applyToAll: boolean, refresh: boolean, onEvent: (event: RecommendationEvent) => void, signal?: AbortSignal, filters: { niche?: string; workModel?: string; state?: string; city?: string; neighborhood?: string; street?: string; zipCode?: string; preferences?: string } = {}): Promise<void> {
      const form = new FormData()
      form.append("savedResumeId", String(savedResumeId))
      form.append("applyToAll", String(applyToAll))
      form.append("refresh", String(refresh))
      for (const [key, value] of Object.entries(filters)) if (value) form.append(key, value)
      const response = await request("/recommendations", { method: "POST", body: form, signal })
      await readStream(response, onEvent)
    },

    searches(): Promise<SavedSearch[]> {
      return call<SavedSearch[]>("/recommendations/searches")
    },

    // DELETE /recommendations/searches/{id}
    deleteSearch(id: number): Promise<void> {
      return call(`/recommendations/searches/${id}`, "DELETE")
    },

    async saved(id: number): Promise<Recommended[]> {
      return (await call<{ vacancies: Recommended[] }>(`/recommendations/searches/${id}`)).vacancies
    },
  },

  candidates: {
    // GET /candidates/search?vacancyId=: stream com os currículos salvos que a IA aprovou para a vaga, em lotes
    async search(
      vacancyId: number,
      refresh: boolean,
      onEvent: (event: CandidateEvent) => void,
      signal?: AbortSignal,
    ): Promise<void> {
      await readStream(await request(`/candidates/search?vacancyId=${vacancyId}&refresh=${refresh}`, { signal }), onEvent)
    },

    searches(): Promise<SavedSearch[]> {
      return call<SavedSearch[]>("/candidates/searches")
    },

    // DELETE /candidates/searches/{id}
    deleteSearch(id: number): Promise<void> {
      return call(`/candidates/searches/${id}`, "DELETE")
    },

    async saved(id: number): Promise<Candidate[]> {
      return (await call<{ candidates: Candidate[] }>(`/candidates/searches/${id}`)).candidates
    },

    // GET /candidates/{id}: o texto do currículo
    detail(id: number): Promise<CandidateDetail> {
      return call<CandidateDetail>(`/candidates/${id}`)
    },

    // GET /candidates/{id}/file: o arquivo, para abrir no navegador (devolve uma URL temporária)
    async fileUrl(id: number): Promise<string> {
      const response = await request(`/candidates/${id}/file`)
      return URL.createObjectURL(await response.blob())
    },
  },

  vacancyInvitations: {
    // POST /vacancy-invitations: convida o dono de um currículo salvo para uma vaga
    create(vacancyId: number, savedResumeId: number): Promise<VacancyInvite> {
      return call<VacancyInvite>("/vacancy-invitations", "POST", { vacancyId, savedResumeId })
    },

    // GET /vacancy-invitations/me
    listMine(): Promise<VacancyInvite[]> {
      return call<VacancyInvite[]>("/vacancy-invitations/me")
    },

    // POST /vacancy-invitations/{id}/accept: vira uma candidatura à vaga com o currículo do convite
    accept(id: number): Promise<VacancyInvite> {
      return call<VacancyInvite>(`/vacancy-invitations/${id}/accept`, "POST")
    },

    decline(id: number): Promise<VacancyInvite> {
      return call<VacancyInvite>(`/vacancy-invitations/${id}/decline`, "POST")
    },
  },

  savedResumes: {
    // GET /saved-resumes: os currículos guardados por quem está logado
    list(): Promise<SavedResume[]> {
      return call<SavedResume[]>("/saved-resumes")
    },

    // POST /saved-resumes (multipart: title e file, PDF ou DOCX)
    create(title: string, file: File): Promise<SavedResume> {
      const form = new FormData()
      form.append("title", title)
      form.append("file", file)
      return upload<SavedResume>("/saved-resumes", "POST", form)
    },

    // PATCH /saved-resumes/{id}
    rename(id: number, title: string): Promise<SavedResume> {
      return call<SavedResume>(`/saved-resumes/${id}`, "PATCH", { title })
    },

    // GET /saved-resumes/{id}/file
    // GET /saved-resumes/{id}/file: o arquivo, para mostrar na tela
    async content(id: number): Promise<Blob> {
      return (await request(`/saved-resumes/${id}/file`)).blob()
    },

    async download(saved: Pick<SavedResume, "id" | "file_name">): Promise<void> {
      const response = await request(`/saved-resumes/${saved.id}/file`)
      const url = URL.createObjectURL(await response.blob())
      const link = document.createElement("a")
      link.href = url
      link.download = saved.file_name
      link.click()
      URL.revokeObjectURL(url)
    },

    // DELETE /saved-resumes/{id}
    remove(id: number): Promise<void> {
      return call(`/saved-resumes/${id}`, "DELETE")
    },
  },

  resumes: {
    // GET /resumes/me
    listMine(): Promise<Resume[]> {
      return call<Resume[]>("/resumes/me")
    },

    // GET /resumes (admin, ou quem tem a permissão de candidaturas em uma empresa: só as vagas dela)
    listAll(): Promise<Resume[]> {
      return call<Resume[]>("/resumes")
    },

    // POST /resumes (multipart: vacancyId e um arquivo PDF/DOCX, ou o id de um currículo salvo).
    // A análise da IA começa em seguida.
    create(vacancyId: number, source: File | number): Promise<Resume> {
      const form = new FormData()
      form.append("vacancyId", String(vacancyId))
      if (typeof source === "number") form.append("savedResumeId", String(source))
      else form.append("file", source)
      return upload<Resume>("/resumes", "POST", form)
    },

    // GET /resumes/{id}/file: baixa o arquivo original
    async download(resume: Resume): Promise<void> {
      const response = await request(`/resumes/${resume.id}/file`)
      const url = URL.createObjectURL(await response.blob())
      const link = document.createElement("a")
      link.href = url
      link.download = resume.file_name
      link.click()
      URL.revokeObjectURL(url)
    },

    // PATCH /resumes/{id}/stage (admin): muda a etapa de um candidato aprovado e o sistema avisa por e-mail
    setStage(id: number, stage: string): Promise<Resume> {
      return call<Resume>(`/resumes/${id}/stage`, "PATCH", { stage })
    },

    // DELETE /resumes/{id}
    remove(id: number): Promise<void> {
      return call(`/resumes/${id}`, "DELETE")
    },
  },
}

export type { ResumeStatus }

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Algo deu errado. Tente de novo."
}
