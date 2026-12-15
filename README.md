<div align="center">

# rhhub.

**Recrutamento com análise de currículos feita por IA.**
Publique vagas, receba candidaturas, acompanhe cada etapa do processo seletivo e deixe a triagem inicial por conta da inteligência artificial.

[![CI](https://img.shields.io/github/actions/workflow/status/BrayanDevZN/AgentRH/ci.yml?branch=main&style=for-the-badge&label=CI&logo=githubactions&logoColor=white&labelColor=2088FF)](https://github.com/BrayanDevZN/AgentRH/actions/workflows/ci.yml)
![Último commit](https://img.shields.io/github/last-commit/BrayanDevZN/AgentRH?style=for-the-badge&logo=git&logoColor=white&labelColor=F05032&color=F05032)
![Testes](https://img.shields.io/badge/TESTES-120-2EA44F?style=for-the-badge&labelColor=2EA44F&logo=pytest&logoColor=white)
![Unit](https://img.shields.io/badge/UNIT-39-2EA44F?style=for-the-badge&labelColor=2EA44F&logo=pytest&logoColor=white)
![Integration](https://img.shields.io/badge/INTEGRATION-38-1F6FEB?style=for-the-badge&labelColor=1F6FEB&logo=pytest&logoColor=white)
![Functional](https://img.shields.io/badge/FUNCTIONAL-43-8957E5?style=for-the-badge&labelColor=8957E5&logo=pytest&logoColor=white)

![Python](https://img.shields.io/badge/PYTHON-3.14-3776AB?style=for-the-badge&labelColor=3776AB&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FASTAPI-ASYNC-009688?style=for-the-badge&labelColor=009688&logo=fastapi&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLALCHEMY-2.0-D71F00?style=for-the-badge&labelColor=D71F00&logo=sqlalchemy&logoColor=white)
![React](https://img.shields.io/badge/REACT-19-61DAFB?style=for-the-badge&labelColor=61DAFB&logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TYPESCRIPT-7-3178C6?style=for-the-badge&labelColor=3178C6&logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/VITE-8-646CFF?style=for-the-badge&labelColor=646CFF&logo=vite&logoColor=white)
![Tailwind](https://img.shields.io/badge/TAILWIND-4-06B6D4?style=for-the-badge&labelColor=06B6D4&logo=tailwindcss&logoColor=white)
![Three.js](https://img.shields.io/badge/THREE.JS-3D-049EF4?style=for-the-badge&labelColor=049EF4&logo=threedotjs&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/POSTGRESQL-16-4169E1?style=for-the-badge&labelColor=4169E1&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/REDIS-7-DC382D?style=for-the-badge&labelColor=DC382D&logo=redis&logoColor=white)
![Kafka](https://img.shields.io/badge/KAFKA-EVENTOS-4B4B4B?style=for-the-badge&labelColor=4B4B4B&logo=apachekafka&logoColor=white)
![LangChain](https://img.shields.io/badge/LANGCHAIN-IA-1C3C3C?style=for-the-badge&labelColor=1C3C3C&logo=langchain&logoColor=white)
![Groq](https://img.shields.io/badge/GROQ-IA-F55036?style=for-the-badge&labelColor=F55036&logoColor=white)
![Gmail](https://img.shields.io/badge/YAGMAIL-E--MAIL-EA4335?style=for-the-badge&labelColor=EA4335&logo=gmail&logoColor=white)
![Google](https://img.shields.io/badge/GOOGLE-OAUTH_2.0-4285F4?style=for-the-badge&labelColor=4285F4&logo=google&logoColor=white)
![nginx](https://img.shields.io/badge/NGINX-PROXY-009639?style=for-the-badge&labelColor=009639&logo=nginx&logoColor=white)
![Docker](https://img.shields.io/badge/DOCKER-COMPOSE-2496ED?style=for-the-badge&labelColor=2496ED&logo=docker&logoColor=white)
![Railway](https://img.shields.io/badge/DEPLOY-RAILWAY-853BCE?style=for-the-badge&labelColor=853BCE&logo=railway&logoColor=white)

[Visão geral](#-visão-geral) ·
[Funcionalidades](#-funcionalidades) ·
[Arquitetura](#-arquitetura) ·
[Tecnologias](#-tecnologias) ·
[Como rodar](#-como-rodar) ·
[Testes](#-testes) ·
[Deploy](#-deploy) ·
[Documentação](#-documentação)

</div>

---

## 📌 Visão geral

O **RhHub** é uma plataforma de recrutamento com dois papéis:

- **Candidato:** cria a conta (e-mail e senha ou Google), escolhe uma vaga, envia o currículo em PDF ou DOCX e acompanha o resultado e a etapa em que está, com avisos por e-mail e dentro do app.
- **Empresa (qualquer pessoa logada):** cadastra uma empresa (CNPJ, nicho, logo, cidade, site), vira a dona, publica quantas vagas quiser, convida funcionários e define o que cada um pode fazer. Define as etapas do processo, vê quantos candidatos cada vaga tem e move os aprovados de etapa.
- **Administrador do sistema:** gerencia usuários e pode agir em qualquer empresa.

Quando um currículo chega, ele **não é analisado na hora da requisição**: vai para uma fila (Kafka), um consumidor extrai o texto, pergunta à IA se o candidato combina com a vaga, grava o resultado e dispara o e-mail. Assim o envio responde rápido, e uma falha da IA ou do e-mail não perde a candidatura.

Este repositório é a versão **Python** do RhHub: o AgentRH original (FastAPI) ganhou a arquitetura, o front end e as funcionalidades da versão Java do [RhHub](https://github.com/BrayanDevZN/RhHub). As rotas, os cookies, as filas e as regras de negócio são os mesmos; o que muda é a tecnologia (FastAPI e aiokafka no lugar de Spring) e o envio de e-mail, que usa **yagmail** em vez do webhook do n8n.

## ✨ Funcionalidades

| Área | O que faz |
|---|---|
| **Autenticação** | Cadastro com código por e-mail, login com e-mail e senha, **2FA opcional** por e-mail, recuperação de senha e login/cadastro com **Google**. Sessão por cookies `HttpOnly`, com renovação por refresh token |
| **Conta** | CPF, idade e gênero obrigatórios (o Google pede num passo extra após o cadastro), foto de perfil (JPEG, PNG ou WebP até 2 MB), exclusão da conta |
| **Empresas** | Cadastro com **CNPJ** (validado) e nicho obrigatórios; cidade, site, Instagram, descrição e logo são opcionais. Aba **Empresas** com pesquisa por nome, nicho, cidade ou CNPJ. Uma empresa tem **n vagas**, e a vaga só pode ser criada dentro de uma empresa |
| **Equipe e permissões** | A dona **convida funcionários** por e-mail (o convite aparece na aba Empresas, e a pessoa aceita ou recusa) e define as permissões de cada um: `vacancies` (vagas), `resumes` (candidaturas e etapas), `members` (equipe) e `company` (dados da empresa). Ninguém concede o que não tem; a dona não perde permissões nem é removida |
| **Vagas** | Nome único dentro da empresa, descrição, requisitos e responsabilidades, foto de capa, **data de expiração opcional**, contador de candidatos (para admins) |
| **Etapas do processo** | Por padrão *Triagem → Entrevista → Contratado*. Só a **Triagem é obrigatória**; o admin remove, troca ou acrescenta etapas |
| **Candidaturas** | Upload validado pelo conteúdo do arquivo, uma candidatura por vaga, análise da IA em segundo plano, resultado `pending`, `aproved` ou `recuse` |
| **Notificações** | E-mail a cada resultado e mudança de etapa, e **sino dentro do app** com contador de não lidos, lista e atalho para o assunto |
| **Administração** | Gestão de usuários e papéis, visão de todas as candidaturas, admin raiz criado no primeiro acesso |
| **Segurança** | BCrypt (custo 12), JWT HS256, CORS restrito, cabeçalhos de segurança, **rate limit por IP** no Redis |

## 🏗️ Arquitetura

### Visão de ponta a ponta

```mermaid
flowchart LR
    U([Navegador<br/>React + Vite]) -->|HTTPS · cookies HttpOnly| N[nginx<br/>front + proxy]
    N -->|/api · /oauth2| API[API<br/>FastAPI]
    API --> PG[(PostgreSQL)]
    API --> R[(Redis<br/>cache · códigos · refresh · rate limit)]
    API -->|resume.analysis · email.send · vacancy.vector| K{{Kafka}}
    K --> C[Consumers<br/>análise e e-mail]
    C --> PG
    C -->|prompt + currículo| LC[LangChain<br/>ChatOpenAI]
    LC --> IA[[LLM<br/>OpenAI · Groq · Ollama · qualquer base URL]]
    C -->|SMTP| M[[yagmail → Gmail]]
    API <-->|OAuth 2.0| G[[Google]]
```

O navegador só conversa com o domínio do front. O nginx serve os arquivos estáticos e **repassa** `/api`, `/oauth2` e `/login/oauth2` para a API, o que mantém os cookies `SameSite` no mesmo site.

### O que acontece quando um candidato envia o currículo

```mermaid
sequenceDiagram
    autonumber
    actor C as Candidato
    participant A as API
    participant DB as PostgreSQL
    participant K as Kafka
    participant W as Consumer
    participant L as LLM
    participant E as yagmail (Gmail)

    C->>A: POST /api/resumes (PDF/DOCX)
    A->>A: valida tipo pelo conteúdo, tamanho e vaga aberta
    A->>DB: grava a candidatura (pending, etapa Triagem)
    A-->>K: publica resume.analysis (sem esperar)
    A-->>C: 201 Created
    K->>W: entrega o job
    W->>L: descrição da vaga + texto do currículo
    L-->>W: DECISÃO | ASSUNTO | HTML
    W->>DB: grava aproved ou recuse e o motivo
    W-->>K: publica email.send
    K->>W: entrega o e-mail
    W->>E: envia por SMTP
    E-->>C: e-mail com o resultado
    Note over C,A: o front consulta /api/resumes/me e o sino /api/notifications
```

Se o Kafka estiver fora na hora do envio, a candidatura continua `pending` e o `PendingResumeRepublisher` a reenfileira depois. Jobs que falham repetidamente (análise: 4 tentativas; e-mail: 3, com espera de 2, 4 e 8 s) vão para o tópico `.DLT` e para uma **dead letter queue** gravada no banco.

### Arquitetura em camadas do back end

```mermaid
flowchart TB
    subgraph application [application/web: entrega as rotas]
        CT[Rotas · filtros · CORS · erros padronizados]
    end
    subgraph service [service: casos de uso]
        SV[Auth · Users · Vacancy · Resume · Stages · Notifications · Analyze]
    end
    subgraph domain [domain: regras de negócio]
        DM[Modelos · Rules · JWT · AccessPolicy · Stages]
    end
    subgraph infra [infra: implementa o acesso ao mundo externo]
        IF[Banco · Redis · Kafka · LLM · E-mail · Google · Security]
    end
    CT --> SV --> DM
    SV -. contratos .-> IF
```

| Camada | Responsabilidade |
|---|---|
| `domain` | Regras que não dependem de nada externo: modelos (`Vacancy`, `Resume`, `User`…), validações (`rules`), etapas (`stages`), JWT e política de acesso. Não conhece banco, rede nem FastAPI |
| `service` | Orquestra o domínio e os adaptadores para cumprir cada caso de uso |
| `application/web` | Rotas REST sob `/api`, filtros (autenticação, rate limit, cabeçalhos), CORS e erros no formato `{status, error, message, path}` |
| `infra` | Repositórios SQL, Redis, Kafka, provedor de IA, e-mail (yagmail), Google OAuth e segurança |
| `container.py` | Monta todas as dependências em um lugar só, com pontos de troca para os testes |

O fluxo de uma requisição é `application` → `service` → `domain` + `infra`. Isso permite testar os serviços com peças em memória e trocar uma implementação (por exemplo, o provedor de IA) sem mexer nas regras.

### Decisões de projeto

- **Assíncrono de ponta a ponta.** FastAPI, SQLAlchemy async, asyncpg, redis.asyncio e aiokafka: nenhum acesso a I/O bloqueia o servidor. O BCrypt e o envio SMTP do yagmail (CPU e rede síncronas) rodam em threads separadas.
- **Análise assíncrona.** Kafka desacopla o envio da análise e do e-mail; há reenfileiramento de pendentes e DLQ.
- **Vagas no Qdrant.** Criar, editar ou excluir uma vaga (ou uma empresa) publica um evento em `vacancy.vector`; o consumer gera o embedding de *nome + descrição* e grava o ponto (payload com `vacancy_id`, `name` e `description`) ou o apaga pelo `vacancy_id`. Ao subir, o consumer acerta o Qdrant com o banco, o que também indexa as vagas que já existiam.
- **Banco duplo.** PostgreSQL em produção e SQLite para rodar sem infraestrutura; as tabelas são criadas na subida e **colunas novas são migradas automaticamente** em bancos já existentes.
- **Tokens fora do alcance do JavaScript.** Sessão em cookies `HttpOnly` + `Secure` + `SameSite`; o cookie do login com Google é `Lax`, porque o navegador descarta `Strict` numa volta vinda de outro site.
- **Sem vazamento de segredos.** Erros do Google e do servidor chegam à tela só como código curto, nunca com a mensagem interna.
- **Falha de aviso não derruba o fluxo.** Gravar uma notificação ou enfileirar um e-mail de etapa é "melhor esforço": o erro vai para o log e o processo segue.

### Cache com Redis (cache-aside)

As leituras mais repetidas passam por um cache no Redis. É o padrão **cache-aside**: lê do cache; se não achar, lê do banco e grava no cache com prazo (TTL); quem altera ou apaga um dado **invalida** a entrada. Cada repositório tem um decorador (`infra/cache`) que se põe na frente do adaptador SQL.

| O que fica em cache | Chave | TTL | Quando é invalidado |
|---|---|---|---|
| Identidade de quem está logado (lida em **toda** requisição autenticada) | `cache:user:identity:{publicId}` | 5 min | Salvar ou apagar o usuário (mudar papel, perfil, excluir conta) |
| Lista de vagas e cada vaga por id | `cache:vacancy:*` | 5 min | Salvar ou apagar vaga, **criar ou apagar candidatura** (muda o contador de candidatos) e apagar usuário (leva as candidaturas junto) |
| Avisos do sino: lista e contador de não lidos | `cache:notif:{userId}:*` | 60 s | Criar aviso, marcar como lido, marcar todos, apagar usuário |

**O que não entra no cache, de propósito:** candidaturas (o status muda a todo instante e o arquivo pode ter 5 MB), fotos (binários de até 2 MB), leituras com credenciais (login, 2FA, troca de senha) e verificações de existência.

- **Sem credenciais no Redis.** A identidade guardada vem sem o hash da senha e sem o id do Google (`User.without_credentials()`).
- **O cache nunca derruba a aplicação.** Toda falha do Redis (erro ou mais de 300 ms) vira "não achei" e a leitura segue pelo banco; depois de uma falha o cache fica desligado por 30 s, para não pagar o tempo limite a cada requisição. Apagar entradas continua sendo tentado.
- **TTL curto como rede de segurança:** se uma invalidação falhar, o dado velho some sozinho em, no máximo, 5 min.
- **Desligar:** `CACHE_ENABLED=false` remove os decoradores e tudo volta a ler direto do banco.

### Modelo de dados

```mermaid
erDiagram
    USERS ||--o{ RESUMES : envia
    USERS ||--o{ NOTIFICATIONS : recebe
    USERS ||--o{ COMPANY_MEMBERS : participa
    COMPANIES ||--o{ COMPANY_MEMBERS : tem
    COMPANIES ||--o{ COMPANY_INVITATIONS : convida
    COMPANIES ||--o{ VACANCIES : publica
    COMPANIES ||--o| COMPANY_PHOTOS : tem
    USERS ||--o| USER_PHOTOS : tem
    VACANCIES ||--o{ RESUMES : recebe
    VACANCIES ||--o| VACANCY_PHOTOS : tem
    USERS {
        bigint id PK
        uuid public_id UK
        string email UK
        string cpf UK
        string role "user | admin"
        string provider "local | google"
    }
    COMPANIES {
        bigint id PK
        string name UK
        string cnpj UK
        string niche
    }
    COMPANY_MEMBERS {
        boolean owner
        string permissions "vacancies, resumes, members, company"
    }
    VACANCIES {
        bigint id PK
        bigint company_id FK
        string name UK
        text stages "uma por linha"
        timestamp expires_at "opcional"
    }
    RESUMES {
        bigint id PK
        string status "pending | aproved | recuse"
        string stage "etapa atual"
        text reason
    }
    NOTIFICATIONS {
        bigint id PK
        string title
        boolean is_read
        string link
    }
```

Apagar um usuário ou uma vaga apaga, em cascata, as candidaturas, fotos e avisos ligados a eles. A tabela `dead_letters` guarda as mensagens que esgotaram as tentativas (única por tópico, partição e offset).

### Primeiro acesso: criando o administrador

Sem `ADMIN_EMAIL`, o sistema sobe sem administrador. Enquanto não existir um, a tela de login leva direto para
**`/configurar`**, que é o cadastro normal (e-mail confirmado por código) só que a conta criada **vira administradora e
raiz**. Depois disso a configuração fecha: `GET /api/setup/status` passa a responder `{"setup_required": false}` e
`POST /api/setup/admin` responde `409`, então ninguém consegue criar um segundo admin por essa rota. Novos admins só
são promovidos pelo raiz, em `/admin/usuarios`.

### IA com LangChain

A comunicação com o modelo passa pelo **LangChain** (`ChatOpenAI`, em `infra/llm/providers.py`): o serviço de análise monta
duas mensagens (sistema = prompt de triagem, humano = vaga + currículo) e chama `ainvoke`. Como o cliente fala o protocolo
da OpenAI, **trocar de modelo ou de provedor é só configuração**:

| Quero usar | Configuração |
|---|---|
| Ollama local, sem chave | `LLM_BASE_URL=http://localhost:11434/v1` e `LLM_MODEL=llama3` |
| OpenRouter, vLLM, LM Studio ou outro | `LLM_BASE_URL=<url>/v1`, `LLM_MODEL=<modelo>` e, se pedir, `LLM_API_KEY` |
| OpenAI | `open_ai_key` (ou `LLM_BASE_URL=https://api.openai.com/v1` + `LLM_API_KEY`) |
| Groq | `groq_key` |

Ordem de escolha: `LLM_BASE_URL` → `OPENAI_API_KEY` → `GROQ_API_KEY`. Sem nenhuma das três, a análise falha com uma
mensagem clara e a candidatura continua `pending`. Erros 429 e falhas transitórias são repetidos pelo cliente (2 vezes,
respeitando o `Retry-After`).

## 🧰 Tecnologias

| Camada | Tecnologias |
|---|---|
| **Back end** | Python 3.14, FastAPI, SQLAlchemy 2 async (SQL puro), asyncpg, aiosqlite, redis-py asyncio, aiokafka, httpx, LangChain |
| **Documentos** | pypdf (PDF) e python-docx (DOCX) para extrair o texto do currículo |
| **Front end** | React 19, TypeScript, Vite 8, Tailwind CSS 4, React Router 7, Base UI + componentes no estilo shadcn/ui, lucide-react, Three.js (`@react-three/fiber` e `drei`) na cena 3D do login |
| **Dados** | PostgreSQL 16, Redis 7 (códigos de verificação, refresh tokens, rate limit e **cache-aside** das leituras), Apache Kafka (tópicos `resume.analysis`, `email.send` e `vacancy.vector`), Qdrant (vetores das vagas) |
| **IA** | **LangChain** (`langchain-openai`, `ChatOpenAI`) falando com qualquer servidor compatível com a API da OpenAI: OpenAI, Groq, Ollama, vLLM, LM Studio, OpenRouter… Aceita **base URL** e **chave de API opcional**. O prompt de triagem fica em `src/backend/resources/prompt/resume_analysis.md` |
| **E-mail** | yagmail (SMTP do Gmail com senha de app); templates HTML em `src/backend/resources/templates` |
| **Autenticação** | BCrypt, JWT, Google OAuth 2.0, 2FA por e-mail |
| **Infra** | Docker e Docker Compose, nginx, Railway, GitHub Actions |
| **Testes** | pytest, pytest-asyncio, FastAPI TestClient, fakeredis |

## 📁 Estrutura do repositório

```text
AgentRH/
├── src/
│   ├── backend/                    # API e consumers (Python / FastAPI)
│   │   ├── rhhub/
│   │   │   ├── domain/             # modelos, regras, JWT, etapas
│   │   │   ├── service/            # casos de uso
│   │   │   ├── application/web/    # app, filtros, rotas
│   │   │   ├── infra/              # banco, redis, cache, kafka, llm, email, google, security
│   │   │   ├── container.py        # montagem das dependências
│   │   │   ├── main.py             # API       (uvicorn rhhub.main:app)
│   │   │   └── consumer.py         # consumers (python -m rhhub.consumer)
│   │   ├── resources/              # prompt da IA e templates de e-mail
│   │   └── kafka/                  # entrypoint do broker
│   └── frontend/                   # SPA React + nginx
│       └── src/
│           ├── pages/              # Login, Cadastro, Vagas, Candidaturas, Perfil, Admin…
│           ├── components/         # layout, sino, etapas, tabela de candidaturas, ui/
│           └── lib/                # api.ts (cliente HTTP), auth, tipos, formatação
├── tests/                          # unit, integration e functional (pytest)
├── Dockerfile · Dockerfile.Api · Dockerfile.Consumer · Dockerfile.kafka · Dockerfile.front
├── compose.yml                     # Postgres, Redis, Kafka, API, consumer e front
├── railway.*.json                  # configuração de cada serviço no Railway
└── .github/                        # CI, templates de PR e issue, dependabot, CODEOWNERS
```

## 🚀 Como rodar

### Com Docker Compose (recomendado)

Pré-requisitos: Docker e Docker Compose.

```bash
cp .env.compose.example .env
# edite o .env: senhas, ADMIN_EMAIL, ADMIN_PASSWORD, JWT_SECRET e as chaves de IA e e-mail
docker compose up --build
```

O front fica em <http://localhost:9000> e repassa `/api` para a API. Para http local, mantenha `COOKIE_SECURE=false` e `FRONTEND_URL=http://localhost:9000` (já vêm no exemplo).

### Em desenvolvimento

Back end (Python 3.14):

```bash
python -m venv .venv
.venv/bin/pip install -r src/backend/requirements-dev.txt
cp src/backend/.env.example .env                  # na raiz do projeto; preencha

cd src/backend
../../.venv/bin/uvicorn rhhub.main:app --reload   # API
../../.venv/bin/python -m rhhub.consumer          # consumers (precisam de Kafka)
```

Front end (Node 22):

```bash
cd src/frontend
npm ci
npm run dev
```

O back end lê o **`.env` da raiz do projeto** (procura subindo as pastas; `ENV_FILE=/caminho/.env` aponta outro). Se o arquivo não existir, usa só as variáveis do ambiente, e uma variável já definida no ambiente sempre vence a do arquivo. Nos containers não há `.env`: o compose injeta as variáveis.

Sem `DATABASE_URL` a API usa SQLite. Sem Redis ela segue funcionando, sem cache, mas os códigos de verificação por e-mail dependem dele.

### Variáveis de ambiente principais

| Variável | Para que serve |
|---|---|
| `ADMIN_EMAIL` · `ADMIN_PASSWORD` | **Opcionais.** Se definidos, criam o admin raiz na subida. Sem eles, o primeiro acesso cria o administrador (veja abaixo) |
| `JWT_SECRET` | Segredo dos tokens (32+ caracteres) |
| `DATABASE_URL` · `REDIS_HOST` · `REDIS_PORT` · `REDIS_PASSWORD` · `KAFKA_URL` | Conexões. `DATABASE_URL` no formato `postgresql+asyncpg://…`; sem ela, a API usa SQLite (`SQLITE_PATH`) |
| `QDRANT_URL` · `QDRANT_KEY` | Servidor Qdrant e chave (opcional). **Sem `QDRANT_URL` o Qdrant roda local, em disco** (`QDRANT_PATH`, padrão `./data/qdrant`) e a collection (`QDRANT_COLLECTION`, padrão `vacancies`) é criada se não existir. O modo local aceita um processo só: quem grava é o consumer |
| `EMBEDDING_MODEL` · `EMBEDDING_DIMENSION` | Modelo do sentence-transformers, carregado ao iniciar. Vazio: `paraphrase-multilingual-MiniLM-L12-v2` (384). Em outro modelo, a dimensão vem do próprio modelo; se você definir uma que não bate, o app avisa |
| `RERANKING_MODEL` | Cross-encoder que ordena os candidatos da recomendação (a porcentagem mostrada é a similaridade real do vetor) (vazio: `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`; `none` desliga). Carregado ao iniciar |
| `KAFKA_VECTOR_TOPIC` | Tópico dos eventos de vaga para o Qdrant (padrão `vacancy.vector`) |
| `KAFKA_API_USER` · `KAFKA_API_KEY` | Autenticação SASL/PLAIN do Kafka (chave de 32+ caracteres) |
| `LLM_BASE_URL` · `LLM_API_KEY` · `LLM_MODEL` | IA via LangChain: URL base de qualquer servidor compatível com a OpenAI. **A chave é opcional** (Ollama, vLLM e LM Studio locais não pedem). Tem prioridade sobre as chaves abaixo |
| `groq_key` ou `open_ai_key` | Atalhos para Groq e OpenAI quando `LLM_BASE_URL` não está definida (a OpenAI tem prioridade) |
| `email_user` · `password_user` | Conta Gmail e senha de app usadas pelo yagmail |
| `GOOGLE_OAUTH_ENABLED` · `GOOGLE_CLIENT_ID` · `GOOGLE_CLIENT_SECRET` · `GOOGLE_REDIRECT_URI` | Login com Google (desligado por padrão) |
| `FRONTEND_URL` | Origem liberada no CORS e destino do retorno do Google |
| `BACKEND_URL` | Lida pelo **front** (nginx): para onde repassar `/api` |
| `COOKIE_SECURE` · `COOKIE_SAMESITE` | Atributos dos cookies de sessão |
| `CACHE_ENABLED` | `false` desliga o cache Redis das leituras (padrão: ligado) |
| `ENVIRONMENT` | `test` mostra os códigos na resposta, troca a IA por uma resposta fixa e não envia e-mail |

A lista completa, com exemplos, está em [`src/backend/.env.example`](src/backend/.env.example).

## 🧪 Testes

Os testes ficam em `tests/` e são divididos em **três categorias**, uma por pasta (o marcador do pytest é posto sozinho pelo `conftest.py`). Todos rodam no **ambiente de teste** (`ENVIRONMENT=test`): os códigos de verificação voltam na resposta, a IA é substituída por uma resposta fixa e os cookies não exigem HTTPS, então nada depende de e-mail nem de chave externa.

| Categoria | Pasta | O que testa | Precisa de | Testes |
|---|---|---|---|---|
| **Unit** | `tests/unit` | Regras de domínio, JWT, política de acesso, etapas, validações, configuração, composição de e-mail | Nada: roda só na memória | 39 |
| **Integration** | `tests/integration` | Uma peça de infraestrutura de cada vez: repositórios e migração de tabelas em SQLite, Redis em memória, cache, consumo Kafka com retry e DLQ, clientes HTTP (Google, LLM), leitura de PDF e DOCX | Nada externo; o teste com Kafka real só roda se `KAFKA_TEST_URL` estiver definido | 38 |
| **Functional** | `tests/functional` | O sistema por fora: a API HTTP inteira (login, vagas, etapas, candidaturas, notificações, administração, retorno do Google) e o fluxo completo candidatura → fila → análise → e-mail | Nada externo | 43 |

```bash
python -m pytest tests -q                  # tudo
python -m pytest tests/unit -q             # só unit
python -m pytest tests -m integration -q   # só integration
python -m pytest tests -m functional -q    # só functional
```

No front, o CI roda lint e build:

```bash
cd src/frontend
npm run lint && npm run build
```

O workflow [`ci.yml`](.github/workflows/ci.yml) roda o `pytest`, o lint e o build do front, a conferência de que `Dockerfile` e `Dockerfile.front` são idênticos e o build das imagens Docker. Roda a cada push na `main` e em todo pull request.

## ☁️ Deploy

O projeto roda no **Railway** com um serviço por Dockerfile:

| Serviço | Dockerfile | Observação |
|---|---|---|
| Front (nginx) | `Dockerfile` | Lê `BACKEND_URL` e repassa `/api`, `/oauth2` e `/login/oauth2` |
| API | `Dockerfile.Api` | `railway.api.json`; sobe com `KAFKA_CONSUMERS_ENABLED=false` (só publica) |
| Consumers (análise e e-mail) | `Dockerfile.Consumer` | `railway.consumer.json` |
| Kafka | `Dockerfile.kafka` | Precisa de um **volume** em `/var/lib/kafka/data`, senão cada reinício apaga os tópicos |

Front e API precisam responder **no mesmo domínio** (via proxy do nginx), porque os cookies de sessão são `SameSite=Strict`.

## 📚 Documentação

| Documento | Conteúdo |
|---|---|
| [`src/backend/.env.example`](src/backend/.env.example) | Todas as variáveis do back end, comentadas |
| [`.env.compose.example`](.env.compose.example) | Variáveis do `compose.yml` |

## 👥 Autoria

Desenvolvido por [Brayan](https://github.com/BrayanDevZN) e [DuduSouza10](https://github.com/DuduSouza10).
