// Formatos que a API devolve (campos em snake_case). Ver a seção 4.5 da DOCUMENTACAO.md.

export type Role = "admin" | "user"
export type Gender = "male" | "female" | "other"
export type ResumeStatus = "aproved" | "recuse" | "pending"
export type Provider = "local" | "google"

export type User = {
  id: number
  public_id: string
  name: string
  email: string
  cpf: string | null
  age: number | null
  gender: Gender | null
  two_factor: boolean // verificação em duas etapas por e-mail
  role: Role
  provider: Provider
  has_photo?: boolean // só vem em GET /users/me
  created_at: string
}

export const STATES = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split(" ")

/** Cidade do IBGE (autocompletar do local). */
export type City = { id: number; name: string; state: string; label: string }

export type ZipAddress = {
  zip_code: string
  street?: string
  neighborhood?: string
  city: string
  state: string
  ibge_id?: number
}

export type VacancyLocation = {
  state: string
  city: string
  label: string
  neighborhood?: string
  street?: string
  number?: string
  zip_code?: string
  complement?: string
}

export type WorkModel = "presencial" | "hibrido" | "remoto"

export const WORK_MODEL_LABEL: Record<WorkModel, string> = {
  presencial: "Presencial",
  hibrido: "Híbrido",
  remoto: "Remoto",
}

export type Vacancy = {
  id: number
  name: string
  description: string // obrigatória
  requirements?: string // opcional
  responsibilities?: string // opcional
  preferences?: string // opcional e interna: só quem gerencia a vaga recebe; a IA da triagem lê
  niche?: string // o da vaga, ou o da empresa quando a vaga não definiu
  work_model?: WorkModel // vagas antigas não têm
  location?: VacancyLocation // obrigatório (estado e cidade) quando a vaga não é remota
  has_photo: boolean
  company_id?: number // vagas novas sempre têm empresa; vagas antigas podem não ter
  company_name?: string
  stages: string[] // etapas do processo seletivo; a primeira é sempre a Triagem
  expires_at?: string // opcional: depois dessa data a vaga não recebe candidaturas
  applicants?: number // número de candidaturas; só admins recebem
  created_by?: number // só admins recebem
  created_at: string
}

export type Resume = {
  id: number
  user_id: number
  vacancy_id: number
  file_name: string
  content_type: string // application/pdf ou DOCX
  status: ResumeStatus
  reason: string | null
  stage: string // etapa atual do candidato (uma das etapas da vaga)
  candidate_name?: string // só vem para quem analisa as candidaturas
  created_at: string
}

export type SavedResume = {
  id: number
  title: string // o nome que o candidato escolheu
  file_name: string
  content_type: string
  created_at: string
}

export type InviteStatus = "pending" | "accepted" | "declined"

// Um currículo salvo que combina com uma vaga (resultado da busca de candidatos)
export type Candidate = {
  saved_resume_id: number
  title: string
  candidate_name: string | null
  content_type: string
  score: number // similaridade de 0 a 1
  invite_status?: InviteStatus // só quando a empresa já convidou
}

/** Uma linha do stream de /candidates/search. */
export type CandidateEvent =
  | { type: "existing"; searchId: number }
  | { type: "progress"; done: number; total: number }
  | { type: "results"; candidates: Candidate[]; done: number; total: number }
  | { type: "done"; unevaluated: number; cached: boolean }
  | { type: "error"; message: string }

export type CandidateDetail = {
  saved_resume_id: number
  title: string
  candidate_name: string | null
  file_name: string
  content_type: string
  content: string // o texto extraído do currículo
}

// Convite de uma empresa para o candidato se candidatar a uma vaga
export type VacancyInvite = {
  id: number
  vacancy_id: number
  vacancy_name: string | null
  company_id: number | null
  company_name: string | null
  resume_title: string | null
  status: InviteStatus
  created_at: string
  responded_at: string | null
}

export const INVITE_LABEL: Record<InviteStatus, string> = {
  pending: "Aguardando resposta",
  accepted: "Aceito",
  declined: "Recusado",
}

export type SignupData = {
  name: string
  email: string
  cpf: string
  age: number
  gender: Gender
  password: string
}

export const STATUS_LABEL: Record<ResumeStatus, string> = {
  aproved: "Aprovado",
  recuse: "Recusado",
  pending: "Em análise",
}

export const GENDER_LABEL: Record<Gender, string> = {
  male: "Masculino",
  female: "Feminino",
  other: "Outro",
}

/** A Triagem (análise do currículo) é obrigatória em toda vaga e sempre a primeira etapa. */
export const SCREENING_STAGE = "Triagem"
export const DEFAULT_STAGES = [SCREENING_STAGE, "Entrevista", "Contratado"]
export const MAX_STAGES = 10

/** Conta que entrou com o Google e ainda não informou CPF, idade e gênero (todos obrigatórios). */
export function isProfileIncomplete(user: Pick<User, "cpf" | "age" | "gender" | "provider">) {
  // Contas locais já nascem completas (o cadastro exige os três); o admin raiz criado pelo servidor fica de fora.
  return user.provider === "google" && (!user.cpf || user.age == null || !user.gender)
}

export type AppNotification = {
  id: number
  title: string
  message: string
  link: string | null // rota do app para onde o clique leva
  read: boolean
  created_at: string
}

export type Inbox = { items: AppNotification[]; unread: number }

export type RecommendationStatus = "open" | "sent" | "already" | "failed"

export type Recommended = Vacancy & {
  score: number // 0 a 1: o quanto a vaga se parece com o currículo
  status: RecommendationStatus // sent: o currículo foi enviado agora; already: já tinha se candidatado
  error?: string
}

export type Recommendations = { sent: number; failed: number; vacancies: Recommended[] }

/** Uma linha do stream de /recommendations. */
export type RecommendationEvent =
  | { type: "existing"; searchId: number }
  | { type: "progress"; done: number; total: number }
  | { type: "results"; vacancies: Recommended[]; done: number; total: number }
  | { type: "done"; sent: number; failed: number; unevaluated: number; cached: boolean }
  | { type: "error"; message: string }

export type CompanyPermission = "vacancies" | "resumes" | "members" | "company"

export const PERMISSION_LABEL: Record<CompanyPermission, { label: string; hint: string }> = {
  vacancies: { label: "Vagas", hint: "Criar, editar e excluir as vagas da empresa" },
  resumes: { label: "Candidaturas", hint: "Ver os currículos, baixar e mover os candidatos de etapa" },
  members: { label: "Equipe", hint: "Convidar pessoas, mudar permissões e remover membros" },
  company: { label: "Empresa", hint: "Editar os dados e a logo da empresa" },
}
export const ALL_PERMISSIONS = Object.keys(PERMISSION_LABEL) as CompanyPermission[]

export type Company = {
  id: number
  name: string
  cnpj: string // 14 dígitos
  niche: string
  description?: string
  website?: string
  location?: string
  instagram?: string // só o nome do perfil, sem @
  has_photo: boolean
  members: number
  vacancies: number
  my_permissions?: CompanyPermission[] // só para membros (e admins)
  is_owner?: boolean
  is_member?: boolean // dona ou contratado: só quem é membro vê a equipe
  created_at: string
}

export type CompanyMember = {
  user_id: string // public id
  name: string
  email: string
  owner: boolean
  permissions: CompanyPermission[]
  created_at: string
}

export type Invitation = {
  id: number
  company_id: number
  company_name: string
  email: string
  permissions: CompanyPermission[]
  created_at: string
}

export function formatCnpj(cnpj: string) {
  return cnpj.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, "$1.$2.$3/$4-$5")
}

/** Uma busca salva: `source_id` é o currículo (vagas para você) ou a vaga (buscar candidatos) usado nela. */
export type SavedSearch = {
  id: number
  source_id: number
  title: string
  company_id?: number
  count: number
  updated_at: string
}

/** Assistente: uma conversa com nome, as trocas dela e os anexos. */
export type Conversation = { id: number; name: string; created_at: string }

export type AssistantFile = { id: number; name: string; type: "file" | "image" | "audio"; content_type?: string }

export type AssistantMessage = {
  id: number
  type: "text" | "image" | "file" | "audio"
  user: string
  assistant: string
  files: AssistantFile[]
  resumes: AssistantResume[]
  created_at: string
}

/** Currículo criado ou atualizado pelo assistente: vira um cartão na conversa. */
export type AssistantResume = { id: number; title: string; kind?: "vacancy" | "page"; path?: string } // sem kind, é um currículo

/** Pergunta do cartão: marcar uma opção, várias, ou digitar. */
export type AssistantQuestion = { question: string; type: "single" | "multiple" | "text"; options: string[] }

/** Alteração que o assistente quer fazer e a pessoa permite ou não. */
export type AssistantPermission = { id: string; message: string }

export type AssistantEvent =
  | { type: "tool"; name: string }
  | { type: "renamed"; id: number; name: string }
  | { type: "answer"; text: string; file: AssistantFile | null; transcript?: string | null; resumes?: AssistantResume[]; permissions?: AssistantPermission[]; form?: AssistantQuestion[] }
  | { type: "done" }
  | { type: "error"; message: string }
