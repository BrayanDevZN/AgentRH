# RhHub (Python)

Plataforma de recrutamento: candidatos criam conta e se candidatam a vagas enviando o currículo (PDF ou DOCX). Uma IA
faz a triagem e o resultado chega por e-mail e por aviso no app. Admins gerenciam vagas, etapas e candidaturas.

Esta é a versão **Python** do RhHub, com a mesma arquitetura, o mesmo front e a mesma API da versão Java.

## Stack

| Peça | Tecnologia |
|---|---|
| API | FastAPI, SQLAlchemy async (SQL puro), PostgreSQL (asyncpg) ou SQLite (aiosqlite) |
| Filas | Kafka (aiokafka): tópicos `resume.analysis` e `email.send`, retry com backoff e DLQ (`.DLT` + tabela `dead_letters`) |
| Cache e sessão | Redis: cache-aside, códigos de verificação, refresh tokens e rate limit |
| E-mail | yagmail (Gmail + senha de app) |
| IA | OpenAI ou Groq (`ENVIRONMENT=test` usa uma resposta fixa) |
| Login | E-mail e senha (JWT em cookies HttpOnly), 2FA por e-mail e Google OAuth opcional |
| Front | React 19, Vite, Tailwind e shadcn em `src/frontend`; o nginx faz proxy de `/api` |

## Estrutura

```
src/backend/
  rhhub/
    domain/          regras, modelos, JWT e política de acesso (sem I/O)
    service/         casos de uso: auth, usuários, vagas, candidaturas, análise, avisos
    application/web/ FastAPI: app, filtros e rotas
    infra/           config, database, redis, cache, kafka, email, llm, google, document
    container.py     monta as dependências
    main.py          API       (uvicorn rhhub.main:app)
    consumer.py      consumers (python -m rhhub.consumer)
  resources/         prompt da IA e templates de e-mail
  kafka/             entrypoint da imagem do Kafka
src/frontend/        front
tests/               unit, integration e functional
```

## Como funciona

1. O candidato envia o currículo. A API grava a candidatura como `pending` e publica `{"resumeId": N}` em `resume.analysis`.
2. O consumer lê o texto do PDF/DOCX, chama a IA e grava `aproved` ou `recuse`, com o motivo.
3. O consumer publica o e-mail do resultado em `email.send` e cria um aviso no app. Outro consumer envia o e-mail por yagmail.
4. Mensagens que esgotam as tentativas vão para `<tópico>.DLT` e para a tabela `dead_letters`. Candidaturas `pending`
   antigas são reenfileiradas a cada minuto.

A API roda com `KAFKA_CONSUMERS_ENABLED=false`: ela só publica. Quem lê as filas é o serviço consumer.

## Rodar tudo com Docker

```bash
cp .env.compose.example .env     # preencha os valores
docker compose up --build        # front em http://localhost:9000
```

Sobem Postgres, Redis, Kafka, API, consumer e front. A API fica atrás do nginx do front, em `/api`, no mesmo domínio
por causa dos cookies.

## Rodar local

```bash
python -m venv .venv && .venv/bin/pip install -r src/backend/requirements-dev.txt
cp src/backend/.env.example src/backend/.env      # preencha

cd src/backend
../../.venv/bin/uvicorn rhhub.main:app --reload   # API
../../.venv/bin/python -m rhhub.consumer          # consumers (precisam de Kafka)

cd ../frontend && npm ci && npm run dev           # front
```

Sem `DATABASE_URL` a API usa SQLite. Sem Redis ela segue funcionando, sem cache, mas os códigos de verificação por
e-mail dependem dele.

## Variáveis de ambiente

Todas estão comentadas em `src/backend/.env.example` (back) e `.env.compose.example` (compose). As principais:

| Variável | Para quê |
|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://usuario:senha@host:5432/banco`; `none` usa SQLite |
| `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD` | Redis |
| `KAFKA_URL`, `KAFKA_API_USER`, `KAFKA_API_KEY` | Kafka (SASL/PLAIN quando há chave) |
| `email_user`, `password_user` | Conta Gmail e senha de app do yagmail |
| `groq_key`, `open_ai_key` | IA (a OpenAI tem prioridade) |
| `JWT_SECRET` | Segredo dos tokens (32+ caracteres) |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Admin raiz criado na subida |
| `FRONTEND_URL`, `COOKIE_SECURE`, `COOKIE_SAMESITE` | CORS e cookies |
| `GOOGLE_OAUTH_ENABLED`, `GOOGLE_*` | Login com Google (desligado por padrão) |
| `ENVIRONMENT` | `test` troca a IA por uma resposta fixa, mostra os códigos na resposta e não envia e-mail |

## Testes

```bash
python -m pytest tests -q
```

Os testes rodam com SQLite, Redis em memória e Kafka e e-mail simulados, e o `ENVIRONMENT=test` é definido sozinho.
Há um teste com Kafka real, pulado a menos que `KAFKA_TEST_URL` esteja definido. O CI (`.github/workflows/ci.yml`)
roda o `pytest`, o lint e build do front e o build das imagens Docker.

## Contrato da API

Rotas, cookies, filas e regras de negócio estão em [`DOCUMENTACAO.md`](DOCUMENTACAO.md). Ele foi escrito na versão
Java, e a versão Python mantém o mesmo contrato.

## Deploy

`railway.api.json`, `railway.consumer.json` e `railway.kafka.json` apontam para os Dockerfiles de cada serviço. O
`Dockerfile` e o `Dockerfile.front` do front precisam ser idênticos, e o CI confere.
