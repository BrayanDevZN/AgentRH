<div align="center">

# rhhub.

**Recrutamento com análise de currículos feita por IA.**
Publique vagas, receba candidaturas, acompanhe cada etapa do processo seletivo e deixe a triagem inicial por conta da inteligência artificial.

[![CI](https://img.shields.io/github/actions/workflow/status/BrayanDevZN/AgentRH/ci.yml?branch=main&style=for-the-badge&label=CI&logo=githubactions&logoColor=white&labelColor=2088FF)](https://github.com/BrayanDevZN/AgentRH/actions/workflows/ci.yml)
![Último commit](https://img.shields.io/github/last-commit/BrayanDevZN/AgentRH?style=for-the-badge&logo=git&logoColor=white&labelColor=F05032&color=F05032)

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
[Assistente](#-assistente-multiagente) ·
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
| **Vagas para você** | O candidato escolhe um currículo salvo; a busca vetorial com reranking traz até 20 vagas e a IA confere, de duas em duas, se o currículo serve para cada uma. As aprovadas aparecem na tela à medida que ficam prontas (cache de 60 s) |
| **Assistente** | Agente orquestrador com **subagentes** de currículos, vagas e candidaturas, que age pela conversa: cria currículo em PDF, publica vaga, envia candidatura e explica como usar o app. Aceita PDF, DOCX, imagem e **áudio** ([detalhes](#-assistente-multiagente)) |
| **Página inicial** | Campo para perguntar ao assistente, sugestões prontas e atalhos para as buscas, além dos indicadores e das candidaturas recentes |
| **Buscar candidatos** | A empresa escolhe uma vaga; a busca vetorial com reranking traz até 20 currículos salvos e a IA mostra, de dois em dois, os que servem para ela (cache de 60 s) |
| **Vagas** | Nome único dentro da empresa, descrição, requisitos e responsabilidades, foto de capa, **data de expiração opcional**, contador de candidatos (para admins) |
| **Etapas do processo** | Por padrão *Triagem → Entrevista → Contratado*. Só a **Triagem é obrigatória**; o admin remove, troca ou acrescenta etapas |
| **Candidaturas** | Upload validado pelo conteúdo do arquivo, uma candidatura por vaga, análise da IA em segundo plano, resultado `pending`, `aproved` ou `recuse` |
| **Notificações** | E-mail a cada resultado e mudança de etapa, e **sino dentro do app** com contador de não lidos, lista e atalho para o assunto |
| **Administração** | Gestão de usuários e papéis, visão de todas as candidaturas, admin raiz criado no primeiro acesso |
| **Segurança** | BCrypt (custo 12), JWT HS256, CORS restrito, cabeçalhos de segurança, **rate limit por IP** no Redis |

## 🤖 Assistente multiagente

Um **orquestrador** conversa com a pessoa e chama, como ferramenta, o especialista de cada assunto. Cada subagente tem o próprio prompt e as próprias ferramentas, e age sempre em nome de quem está logado, com as mesmas permissões e regras das telas.

```mermaid
flowchart TB
    U([Pessoa]) <-->|stream NDJSON| O[Orquestrador]
    O --> R[resume_agent<br/>currículos]
    O --> V[vacancy_agent<br/>vagas]
    O --> A[application_agent<br/>candidaturas]
    O --> H[app_help<br/>manual do RhHub]
    O --> M[search_memory · read_file<br/>read_previous_results]
    R --> S[service: as mesmas regras das telas]
    V --> S
    A --> S
    V --> Q[(Qdrant<br/>busca por similaridade)]
```

| Peça | O que faz |
|---|---|
| **Currículos** | Lista, lê, cria, altera, renomeia e exclui os currículos salvos. Gera o **PDF** a partir do texto de cada página, com cor opcional; o que não cabe passa para a página seguinte |
| **Vagas** | Busca por similaridade com várias palavras-chave, lê, publica, altera e exclui. Só mexe nas vagas das empresas em que a pessoa tem a permissão `vacancies` |
| **Candidaturas** | Envia um currículo salvo para uma vaga, mostra status, etapa e o resultado da análise e exclui candidaturas |
| **Ajuda** | Explica como fazer cada coisa e manda um cartão que leva à tela certa |

**Na tela, a conversa vai além do texto:**

- **Cartão de permissão:** enviar candidatura, alterar e excluir só acontecem depois do **Permitir**.
- **Cartão de perguntas:** quando faltam dados, o assistente monta um questionário de múltipla escolha e texto livre.
- **Cartões de vaga:** com **Ver** e **Candidatar-se**, escolhendo o currículo ali mesmo.
- **Cartões de currículo:** abrem o PDF em um painel ao lado, para ver e baixar.
- **Atalhos:** levam à tela sobre a qual se perguntou.

A conversa continua respondendo enquanto a pessoa navega por outras telas. Os ids e nomes do que as ferramentas trouxeram ficam no Redis, para pedidos como "me candidata na segunda".

**Memória:** as últimas trocas ficam no Redis e vão junto em cada mensagem; as antigas são buscadas no Qdrant quando preciso (`search_memory`), e os anexos são relidos do banco (`read_file`). Cada troca vai pelo Kafka para o banco e para o Qdrant.

## 🏗️ Arquitetura

### Visão de ponta a ponta

```mermaid
flowchart LR
    U([Navegador<br/>React + Vite]) -->|HTTPS · cookies HttpOnly| N[nginx<br/>front + proxy]
    N -->|/api · /oauth2| API[API<br/>FastAPI]
    API --> PG[(PostgreSQL)]
    API --> R[(Redis<br/>cache · códigos · refresh · rate limit)]
    API -->|resume.analysis · email.send · vacancy.vector · resume.vector| K{{Kafka}}
    API --> Q[(Qdrant<br/>vagas e currículos)]
    K --> C[Consumers<br/>análise, e-mail e índices]
    C --> Q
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
    subgraph app [app: entrega as rotas]
        AP[Rotas · Depends · middleware · handlers de erro · container]
    end
    subgraph service [service: casos de uso]
        SV[Auth · Users · Companies · Vacancies · Resumes · Stages · Invites · Search · Analyze]
    end
    subgraph repository [repository: dados]
        AS[aside: cache-aside]
        OP[database/operations: ORM async]
        CA[cache: Redis]
        VE[vector: Qdrant]
    end
    subgraph edges [bordas]
        PR[producer / topics / consumers: Kafka]
        UT[utils: e-mail · Google · documentos · embeddings]
        AG[agent: LangChain]
    end
    AP --> SV
    SV --> AS --> OP
    AS --> CA
    SV --> VE
    SV --> PR
    SV --> UT
    SV --> AG
```

| Pasta | Responsabilidade |
|---|---|
| `app` | Rotas REST sob `/api`, dependências (`Depends`: usuário logado, cookies, container), filtros (autenticação, rate limit, cabeçalhos de segurança, CORS), erros no formato `{status, error, message, path}` e o `container.py`, que monta tudo |
| `service` | Os casos de uso e as regras de negócio (`rules`, `stages`, `permissions`), mais o assistente: `subagents`, `tools` e o manual (`help_topics`). Acessam os dados **só pelo `aside`** |
| `repository` | `database` (models, operations e migração em ORM async), `aside` (cache-aside), `cache` (Redis) e `vector` (Qdrant) |
| `auth` | BCrypt, JWT, códigos de verificação e política de acesso |
| `config` | `settings.py` (lê as variáveis de ambiente) e os templates de e-mail em HTML |
| `agent` | Prompts da IA e dos subagentes (`prompts/*.md`) e o cliente LangChain com o ciclo de ferramentas (`response.py`) |
| `utils` | Envio de e-mail (yagmail), leitura de PDF e DOCX, cliente do Google e embeddings/reranking |
| `topics` · `producer` · `consumers` | Kafka: criação dos tópicos, publicação das mensagens e consumo com retry e DLQ |
| `exceptions.py` · `logs.py` | Exceções com status HTTP (`AppException` e filhas) e o log colorido, também gravado em arquivo |

O fluxo de uma requisição é `app` → `service` → `repository` (`aside` → `operations` → banco). Cada operação do banco registra seu início e fim no log e levanta o erro certo quando falha.

### Decisões de projeto

- **Assíncrono de ponta a ponta.** FastAPI, SQLAlchemy async, asyncpg, redis.asyncio e aiokafka: nenhum acesso a I/O bloqueia o servidor. O BCrypt e o envio SMTP do yagmail (CPU e rede síncronas) rodam em threads separadas.
- **Análise assíncrona.** Kafka desacopla o envio da análise e do e-mail; há reenfileiramento de pendentes e DLQ.
- **Vagas e currículos no Qdrant.** Criar, editar ou excluir uma vaga (ou uma empresa) publica um evento em `vacancy.vector`, e salvar ou apagar um currículo publica em `resume.vector`; o consumer gera o embedding de *nome + descrição* e grava o ponto (payload com `vacancy_id`, `name` e `description`) ou o apaga pelo `vacancy_id`. Ao subir, o consumer acerta o Qdrant com o banco, o que também indexa as vagas que já existiam.
- **ORM assíncrono, banco duplo.** SQLAlchemy 2 com models declarativos: PostgreSQL (asyncpg) em produção e SQLite (aiosqlite) para rodar sem infraestrutura. As tabelas são criadas na subida e **colunas novas são migradas automaticamente** em bancos já existentes.
- **Tópicos criados pela própria aplicação.** Ao subir, e a cada minuto no consumer, o `TopicEnsurer` cria os tópicos (e os `.DLT`) que faltarem.
- **Tokens fora do alcance do JavaScript.** Sessão em cookies `HttpOnly` + `Secure` + `SameSite`; o cookie do login com Google é `Lax`, porque o navegador descarta `Strict` numa volta vinda de outro site.
- **Sem vazamento de segredos.** Erros do Google e do servidor chegam à tela só como código curto, nunca com a mensagem interna.
- **Falha de aviso não derruba o fluxo.** Gravar uma notificação ou enfileirar um e-mail de etapa é "melhor esforço": o erro vai para o log e o processo segue.

### Cache com Redis (cache-aside)

As leituras passam pelo `aside`, uma camada por tabela que fica entre o serviço e as operações do banco. É o padrão **cache-aside**:

- **Criar:** grava no banco, guarda o resultado no Redis com prazo (TTL) e descarta as consultas em cache da tabela.
- **Ler:** se está no cache, devolve; se não, lê do banco, guarda e devolve.
- **Alterar ou apagar:** descarta o cache da tabela antes e depois da operação.

As chaves seguem `cache:<tabela>:id:<id>` e `cache:<tabela>:q:<consulta>`. O TTL é de **5 min**, e de **60 s** para candidaturas e avisos, que mudam o tempo todo.

**O que não entra no cache, de propósito:** a senha (hash) e o id do Google do usuário, o arquivo das candidaturas e dos currículos, fotos acima de 256 KB e consultas que juntam tabelas. Do usuário, só a identidade de quem está logado (lida em toda requisição autenticada) e as verificações de existência são guardadas.

- **Sem credenciais no Redis.** A identidade guardada vem sem o hash da senha e sem o id do Google.
- **O cache nunca derruba a aplicação.** Toda falha do Redis (erro ou mais de 300 ms) vira "não achei" e a leitura segue pelo banco; depois de uma falha o cache fica desligado por 30 s, para não pagar o tempo limite a cada requisição.
- **TTL curto como rede de segurança:** se uma invalidação falhar, o dado velho some sozinho.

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

A comunicação com o modelo passa pelo **LangChain** (`ChatOpenAI`, em `agent/response.py`): o serviço de análise monta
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
| **Back end** | Python 3.14, FastAPI, SQLAlchemy 2 async (ORM), asyncpg, aiosqlite, redis-py asyncio, aiokafka, httpx, LangChain |
| **Documentos** | pypdf (PDF) e python-docx (DOCX) para extrair o texto do currículo, e reportlab para gerar o PDF dos currículos criados pelo assistente |
| **Front end** | React 19, TypeScript, Vite 8, Tailwind CSS 4, React Router 7, Base UI + componentes no estilo shadcn/ui, lucide-react, Three.js (`@react-three/fiber` e `drei`) na cena 3D do login |
| **Dados** | PostgreSQL 16, Redis 7 (códigos de verificação, refresh tokens, rate limit e **cache-aside** das leituras), Apache Kafka (tópicos `resume.analysis`, `email.send`, `vacancy.vector` e `resume.vector`), Qdrant (vetores das vagas e dos currículos) |
| **IA** | **LangChain** (`langchain-openai`, `ChatOpenAI`) falando com qualquer servidor compatível com a API da OpenAI: OpenAI, Groq, Ollama, vLLM, LM Studio, OpenRouter… Aceita **base URL** e **chave de API opcional**. O prompt de triagem fica em `src/backend/rhhub/agent/prompts/resume_analysis.md` |
| **E-mail** | yagmail (SMTP do Gmail com senha de app); templates HTML em `src/backend/rhhub/config/templates` |
| **Autenticação** | BCrypt, JWT, Google OAuth 2.0, 2FA por e-mail |
| **Infra** | Docker e Docker Compose, nginx, Railway, GitHub Actions |
| **Testes** | pytest, pytest-asyncio, FastAPI TestClient, fakeredis |

## 📁 Estrutura do repositório

```text
AgentRH/
├── src/
│   ├── backend/                    # API e consumers (Python / FastAPI)
│   │   ├── rhhub/
│   │   │   ├── app/                # API: main, middleware, handlers, depends, container, routes/
│   │   │   ├── service/            # casos de uso e regras de negócio
│   │   │   │   ├── subagents/      # subagentes de currículos, vagas e candidaturas
│   │   │   │   └── tools/          # ferramentas do assistente
│   │   │   ├── repository/         # database (models, operations), aside, cache, vector
│   │   │   ├── auth/               # BCrypt, JWT, códigos, política de acesso
│   │   │   ├── config/             # settings e templates de e-mail
│   │   │   ├── agent/              # prompts e cliente da IA
│   │   │   ├── utils/              # e-mail, Google, documentos, embeddings
│   │   │   ├── topics/             # nomes e criação dos tópicos do Kafka
│   │   │   ├── producer/           # publicação no Kafka
│   │   │   ├── consumers/          # consumo, retry, DLQ e tarefas de fundo
│   │   │   ├── exceptions.py · logs.py
│   │   └── kafka/                  # entrypoint do broker
│   ├── transcription/              # servidor de voz (faster-whisper, API da OpenAI)
│   └── frontend/                   # SPA React + nginx
│       └── src/
│           ├── pages/              # Login, Cadastro, Vagas, Assistente, Candidaturas, Perfil, Admin…
│           ├── components/         # layout, sino, etapas, tabela de candidaturas, ui/
│           └── lib/                # api.ts (cliente HTTP), auth, tipos, formatação
├── tests/                          # unit, integration e functional (pytest)
├── Dockerfile.Api · Dockerfile.Consumer · Dockerfile.kafka · Dockerfile.front · Dockerfile.transcription
├── compose.yml                     # Postgres, Redis, Qdrant, Kafka, transcrição, API, consumer e front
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

O front fica em <http://localhost:9000> e repassa `/api` para a API. O compose sobe também o Qdrant, e os tópicos do Kafka são criados pela própria aplicação. Para http local, mantenha `COOKIE_SECURE=false` e `FRONTEND_URL=http://localhost:9000` (já vêm no exemplo).

### Em desenvolvimento

Back end (Python 3.14):

```bash
python -m venv .venv
.venv/bin/pip install -r src/backend/requirements.txt
cp src/backend/.env.example .env                  # na raiz do projeto; preencha

cd src/backend/rhhub
../../../.venv/bin/uvicorn app.main:app --reload   # API
../../../.venv/bin/python -m consumers.main        # consumers (precisam de Kafka)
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
| `DATABASE_URL` · `REDIS_HOST` · `REDIS_PORT` · `REDIS_PASSWORD` · `KAFKA_URL` | Conexões. `DATABASE_URL` no formato `postgresql+asyncpg://…`; sem ela, a API usa SQLite (`./data/rhhub.db`) |
| `QDRANT_URL` · `QDRANT_KEY` | Servidor Qdrant e chave (opcional). **Sem `QDRANT_URL` o Qdrant roda local, em disco** (`QDRANT_PATH`, padrão `./data/qdrant`) e as collections (`QDRANT_COLLECTION`, padrão `vacancies`, e `QDRANT_RESUMES_COLLECTION`, padrão `resumes`) são criadas se não existir. O modo local aceita um processo só: quem grava é o consumer |
| `EMBEDDING_MODEL` · `EMBEDDING_DIMENSION` | Modelo do sentence-transformers, carregado ao iniciar. Vazio: `paraphrase-multilingual-MiniLM-L12-v2` (384). Em outro modelo, a dimensão vem do próprio modelo; se você definir uma que não bate, o app avisa |
| `RERANKING_MODEL` | Cross-encoder que ordena os candidatos da recomendação (a porcentagem mostrada é a similaridade real do vetor) (vazio: `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`; `none` desliga). Carregado ao iniciar |
| `QDRANT_CHATS_COLLECTION` | Collection da memória do assistente (padrão `chats`) |
| `KAFKA_CHAT_TOPIC` · `KAFKA_CHAT_VECTOR_TOPIC` | Tópicos da gravação das trocas do assistente no banco e da indexação delas no Qdrant (padrão `chat.save` e `chat.vector`) |
| `KAFKA_VECTOR_TOPIC` · `KAFKA_RESUME_VECTOR_TOPIC` | Tópicos dos eventos de vaga e de currículo salvo para o Qdrant (padrão `vacancy.vector` e `resume.vector`) |
| `KAFKA_API_USER` · `KAFKA_API_KEY` | Autenticação SASL/PLAIN do Kafka (chave de 32+ caracteres) |
| `TRANSCRIPTION_BASE_URL` · `TRANSCRIPTION_API_KEY` · `TRANSCRIPTION_MODEL` | Transcrição dos áudios do assistente (`/audio/transcriptions`). Ordem: `TRANSCRIPTION_BASE_URL` → chave da OpenAI → chave da Groq → `LLM_BASE_URL`. **LM Studio e Ollama não transcrevem**: com eles na IA, use uma chave OpenAI/Groq ou um servidor de voz próprio. O `compose.yml` já sobe o serviço `transcription` (faster-whisper, `Dockerfile.transcription`, modelo `WHISPER_MODEL`, padrão `small`, baixado uma vez no volume `whispercache`) e o usa por padrão. Modelo vazio: `whisper-1` (OpenAI e servidor próprio) e `whisper-large-v3-turbo` (Groq) |
| `LLM_BASE_URL` · `LLM_API_KEY` · `LLM_MODEL` | IA via LangChain: URL base de qualquer servidor compatível com a OpenAI. **A chave é opcional** (Ollama, vLLM e LM Studio locais não pedem). Tem prioridade sobre as chaves abaixo |
| `groq_key` ou `open_ai_key` | Atalhos para Groq e OpenAI quando `LLM_BASE_URL` não está definida (a OpenAI tem prioridade) |
| `email_user` · `password_user` | Conta Gmail e senha de app usadas pelo yagmail |
| `GOOGLE_OAUTH_ENABLED` · `GOOGLE_CLIENT_ID` · `GOOGLE_CLIENT_SECRET` · `GOOGLE_REDIRECT_URI` | Login com Google (desligado por padrão) |
| `FRONTEND_URL` | Origem liberada no CORS e destino do retorno do Google |
| `BACKEND_URL` | Lida pelo **front** (nginx): para onde repassar `/api` |
| `COOKIE_SECURE` · `COOKIE_SAMESITE` | Atributos dos cookies de sessão |
| `ENVIRONMENT` | `test` mostra os códigos na resposta, troca a IA por uma resposta fixa e não envia e-mail |

A lista completa, com exemplos, está em [`src/backend/.env.example`](src/backend/.env.example).

## 🧪 Testes

Os testes ficam em `tests/` e são divididos em **três categorias**, uma por pasta (o marcador do pytest é posto sozinho pelo `conftest.py`). Todos rodam no **ambiente de teste** (`ENVIRONMENT=test`): os códigos de verificação voltam na resposta, a IA é substituída por uma resposta fixa e os cookies não exigem HTTPS, então nada depende de e-mail nem de chave externa.

| Categoria | Pasta | O que testa | Precisa de |
|---|---|---|---|
| **Unit** | `tests/unit` | Regras de domínio, JWT, política de acesso, etapas, validações, configuração, composição de e-mail | Nada: roda só na memória |
| **Integration** | `tests/integration` | Uma peça de infraestrutura de cada vez: repositórios e migração de tabelas em SQLite, Redis em memória, cache, consumo Kafka com retry e DLQ, clientes HTTP (Google, LLM), leitura de PDF e DOCX | Nada externo; o teste com Kafka real só roda se `KAFKA_TEST_URL` estiver definido |
| **Functional** | `tests/functional` | O sistema por fora: a API HTTP inteira (login, vagas, etapas, candidaturas, notificações, administração, retorno do Google) e o fluxo completo candidatura → fila → análise → e-mail | Nada externo |

Com as dependências instaladas (`src/backend/requirements.txt`, ver [Como rodar](#-como-rodar)), ative o ambiente:

```bash
source .venv/bin/activate
```

```bash
python -m pytest tests -q                  # tudo
python -m pytest tests/unit -q             # só unit
python -m pytest tests -m integration -q   # só integration
python -m pytest tests -m functional -q    # só functional
python -m pytest tests -m llm -q           # só os que passam pelo agente de IA
python -m pytest tests -m "not llm" -q     # sem eles, como no CI
```

No front, o CI roda lint e build:

```bash
cd src/frontend
npm run lint && npm run build
```

O workflow [`ci.yml`](.github/workflows/ci.yml) roda o `pytest`, o lint e o build do front e o build das imagens Docker. No CI, o `pytest` pula os testes marcados com `llm` (os que passam pelo agente de IA, real ou falso). Roda a cada push na `main` e em todo pull request.

## ☁️ Deploy

O projeto roda no **Railway** com um serviço por Dockerfile:

| Serviço | Dockerfile | Observação |
|---|---|---|
| Front (nginx) | `Dockerfile.front` | Lê `BACKEND_URL` e repassa `/api`, `/oauth2` e `/login/oauth2` |
| API | `Dockerfile.Api` | Sobe com `KAFKA_CONSUMERS_ENABLED=false` (só publica) |
| Consumers (análise e e-mail) | `Dockerfile.Consumer` | Lê as filas; a API só publica |
| Kafka | `Dockerfile.kafka` | Precisa de um **volume** em `/var/lib/kafka/data`, senão cada reinício apaga os tópicos |

Front e API precisam responder **no mesmo domínio** (via proxy do nginx), porque os cookies de sessão são `SameSite=Strict`.

## 📚 Documentação

| Documento | Conteúdo |
|---|---|
| [`src/backend/.env.example`](src/backend/.env.example) | Todas as variáveis do back end, comentadas |
| [`.env.compose.example`](.env.compose.example) | Variáveis do `compose.yml` |

## 👥 Autoria

Desenvolvido por [Brayan](https://github.com/BrayanDevZN) e [DuduSouza10](https://github.com/DuduSouza10).
