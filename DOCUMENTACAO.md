> **Nota:** este documento descreve o contrato do RhHub e foi escrito na versão Java. A versão Python deste repositório
> mantém as mesmas rotas, cookies, filas e regras; as diferenças são de tecnologia (FastAPI/aiokafka no lugar de
> Spring/Kafka, e **yagmail** no lugar do webhook n8n para e-mail, com `email_user`/`password_user`).

<h1 align="center">RhHub</h1>

<p align="center">
  <strong>Plataforma de recrutamento com triagem de currículos por IA.</strong><br>
  Documentação do back end (Java) e das funcionalidades do front end, baseada no <a href="https://github.com/BrayanDevZN/AgentRH">AgentRH</a>.
</p>

<p align="center">
  <img alt="Java 21" src="https://img.shields.io/badge/JAVA-21-ED8B00?style=for-the-badge&logo=openjdk&logoColor=white">
  <img alt="Spring Boot 3" src="https://img.shields.io/badge/SPRING_BOOT-3-6DB33F?style=for-the-badge&logo=springboot&logoColor=white">
  <img alt="Apache Kafka" src="https://img.shields.io/badge/KAFKA-2_TOPICS-231F20?style=for-the-badge&logo=apachekafka&logoColor=white">
  <img alt="PostgreSQL" src="https://img.shields.io/badge/POSTGRESQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white">
  <img alt="Redis" src="https://img.shields.io/badge/REDIS-CACHE_%2B_LIMITES-DC382D?style=for-the-badge&logo=redis&logoColor=white">
</p>

<p align="center">
  <img alt="React 19" src="https://img.shields.io/badge/REACT-19-61DAFB?style=for-the-badge&logo=react&logoColor=black">
  <img alt="TypeScript" src="https://img.shields.io/badge/TYPESCRIPT-5-3178C6?style=for-the-badge&logo=typescript&logoColor=white">
  <img alt="shadcn/ui" src="https://img.shields.io/badge/SHADCN%2FUI-BASE_NOVA-000000?style=for-the-badge&logo=shadcnui&logoColor=white">
  <img alt="Tailwind CSS 4" src="https://img.shields.io/badge/TAILWIND-4-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white">
  <img alt="Three.js" src="https://img.shields.io/badge/THREE.JS-3D-000000?style=for-the-badge&logo=threedotjs&logoColor=white">
  <img alt="Google OAuth" src="https://img.shields.io/badge/GOOGLE-OAUTH_2.0-4285F4?style=for-the-badge&logo=google&logoColor=white">
  <img alt="Docker" src="https://img.shields.io/badge/DOCKER-READY-2496ED?style=for-the-badge&logo=docker&logoColor=white">
</p>

<p align="center">
  <img alt="Front end" src="https://img.shields.io/badge/FRONT_END-PRONTO_COM_API_SIMULADA-brightgreen?style=flat-square">
  <img alt="Back end" src="https://img.shields.io/badge/BACK_END-A_IMPLEMENTAR-orange?style=flat-square">
  <img alt="Origem" src="https://img.shields.io/badge/PORTE_DE-AGENTRH_(PYTHON)-3776AB?style=flat-square&logo=python&logoColor=white">
</p>

---

## Sumário

1. [Visão geral](#1-visão-geral)
2. [Arquitetura](#2-arquitetura)
3. [Do AgentRH para o RhHub](#3-do-agentrh-para-o-rhhub)
4. [Back end](#4-back-end)
   - [Estrutura de pacotes](#41-estrutura-de-pacotes)
   - [Modelo de dados](#42-modelo-de-dados)
   - [Autenticação e sessão](#43-autenticação-e-sessão)
   - [Papéis e permissões](#44-papéis-e-permissões)
   - [API REST](#45-api-rest)
   - [Mensageria com Kafka](#46-mensageria-com-kafka)
   - [Análise por IA](#47-análise-por-ia)
   - [E-mails](#48-e-mails)
   - [Redis: cache e limites](#49-redis-cache-e-limites)
   - [Regras de validação](#410-regras-de-validação)
   - [Padrão de erros](#411-padrão-de-erros)
   - [Configuração](#412-configuração)
   - [Correções em relação ao AgentRH](#413-correções-em-relação-ao-agentrh)
5. [Front end](#5-front-end)
   - [Funcionalidades por módulo](#51-funcionalidades-por-módulo)
   - [Mapa de telas e rotas](#52-mapa-de-telas-e-rotas)
   - [Matriz tela × endpoint](#53-matriz-tela--endpoint)
   - [Recursos transversais](#54-recursos-transversais)
6. [Integração front e back](#6-integração-front-e-back)
7. [Infraestrutura](#7-infraestrutura)
8. [Roadmap](#8-roadmap)
9. [Pontos em aberto](#9-pontos-em-aberto)

**Legenda de status:**
![pronto](https://img.shields.io/badge/-pronto_(simulado)-brightgreen?style=flat-square)
![integrar](https://img.shields.io/badge/-integrar_com_a_API-yellow?style=flat-square)
![back](https://img.shields.io/badge/-depende_do_back_end-orange?style=flat-square)
![ideia](https://img.shields.io/badge/-sugest%C3%A3o-lightgrey?style=flat-square)

---

## 1. Visão geral

O RhHub organiza o ciclo de uma candidatura: cadastro e login, publicação de vagas, envio de currículo em PDF, triagem automática por IA e resultado por e-mail. O **back end** (Spring Boot) expõe a API, o **Kafka** executa o trabalho assíncrono e o **front end** (React) é a interface de candidatos e administradores.

| Perfil | O que faz |
| --- | --- |
| **Candidato** (`user`) | Cria conta, vê vagas, envia currículo, acompanha o resultado, gerencia o perfil |
| **Administrador** (`admin`) | Tudo do candidato, mais publicar e editar vagas, ver todas as candidaturas e gerenciar usuários |
| **Admin raiz** | O admin definido em `ADMIN_EMAIL`. É o único que rebaixa admins e exclui contas de terceiros |

Fluxo de uma candidatura:

```mermaid
sequenceDiagram
    autonumber
    actor C as Candidato
    participant F as React
    participant A as Spring Boot
    participant DB as PostgreSQL
    participant K as Kafka
    participant W as Consumer IA
    participant AI as OpenAI
    participant M as Consumer e-mail

    C->>F: Escolhe a vaga e envia o PDF
    F->>A: POST /api/resumes (multipart)
    A->>DB: Salva a candidatura (pending)
    A->>K: Publica em resume.analysis
    A-->>F: 201 Created
    K->>W: Entrega a mensagem
    W->>DB: Busca PDF, vaga e candidato
    W->>AI: Vaga + currículo
    AI-->>W: decisão | assunto | HTML
    W->>DB: Atualiza status e reason
    W->>K: Publica em email.send
    K->>M: Entrega a mensagem
    M-->>C: E-mail com o resultado
    F->>A: GET /api/resumes/me (polling)
    A-->>F: Status atualizado
```

---

## 2. Arquitetura

```mermaid
flowchart LR
    Browser[Navegador<br/>React + shadcn/ui] -->|HTTPS + cookies HttpOnly| API

    subgraph Backend[Spring Boot]
        API[Controllers REST] --> Svc[Services]
        Svc --> Sec[Spring Security<br/>JWT + OAuth2 Google]
        Svc --> Repo[Spring Data JPA]
        Svc --> Prod[Kafka Producers]
        Cons1[Consumer<br/>resume.analysis]
        Cons2[Consumer<br/>email.send]
    end

    Repo --> PG[(PostgreSQL)]
    Svc --> Redis[(Redis<br/>cache, códigos, rate limit)]
    Prod --> T1{{resume.analysis}}
    Prod --> T2{{email.send}}
    T1 --> Cons1
    T2 --> Cons2
    Cons1 --> OpenAI[OpenAI API]
    Cons1 --> PG
    Cons1 --> T2
    Cons2 --> SMTP[SMTP]
    Sec -. login .-> Google[Google OAuth]
```

| Camada | Responsabilidade | Equivalente no AgentRH |
| --- | --- | --- |
| Controllers | Rotas, validação do corpo, cookies | `src/aplication/handles` + `schema` |
| Services | Regras de negócio e orquestração | `src/service` |
| Security | Hash, JWT, papéis, OAuth | `src/auth` + `dependences` |
| Repositories | Acesso ao banco (JPA) | `src/database/repository` |
| Kafka | Trabalho assíncrono (IA e e-mail) | `src/task` (Celery) |
| Cache | Códigos temporários, rate limit | `src/cache` |
| Integrações | OpenAI e SMTP | `src/utils` |

---

## 3. Do AgentRH para o RhHub

| AgentRH (Python) | RhHub (Java) | Observação |
| --- | --- | --- |
| FastAPI + routers | Spring Web (`@RestController`) | |
| Pydantic | Bean Validation (`@Valid`, records) | |
| SQLAlchemy async + asyncpg | Spring Data JPA + PostgreSQL | Migrações com Flyway |
| bcrypt + PyJWT | `BCryptPasswordEncoder` + jjwt | Cookies `HttpOnly` mantidos |
| Celery + Redis (broker) | **Kafka** com dois topics | Troca principal de arquitetura |
| Redis (cache, códigos) | Spring Data Redis | Mantido |
| `BaseHTTPMiddleware` | `OncePerRequestFilter` | Rate limit global e por usuário |
| OpenAI Responses API | `HttpClient` ou SDK Java | Modelo configurável por variável |
| yagmail | Spring Mail (`JavaMailSender`) | Templates HTML reaproveitados |
| `GET`/`DELETE` com corpo JSON | `POST` ou parâmetros de rota | Navegadores não enviam corpo em `GET` |
| Erros sempre `501` | Códigos HTTP corretos | Ver [seção 4.11](#411-padrão-de-erros) |
| Só login e senha | Login e senha **ou Google OAuth** | Novo |

---

## 4. Back end

### 4.1 Estrutura de pacotes

A arquitetura em camadas (`domain`, `adapter`, `service`, `application` e `infra`), a estrutura de pastas real do código, o banco (PostgreSQL ou SQLite por `DATABASE_URL`) e o estado de cada camada estão em [`src/backend/README.md`](src/backend/README.md).

> O desenho por pacotes de funcionalidade que existia aqui (`auth/`, `user/`, `vacancy/`, `messaging/`...) foi substituído por esse. As seções abaixo seguem como **plano funcional** do back end: o Flyway foi trocado por classes Java de tabela, e Redis, Kafka, e-mail e JWT ainda não foram implementados.

### 4.2 Modelo de dados

```mermaid
erDiagram
    USERS ||--o{ VACANCIES : "created_by"
    USERS ||--o{ RESUMES : "user_id"
    VACANCIES ||--o| VACANCY_PHOTOS : "vacancy_id"
    VACANCIES ||--o{ RESUMES : "vacancy_id"

    USERS {
        bigint id PK
        uuid public_id UK
        varchar name
        varchar email UK
        varchar cpf UK "nulo para conta Google"
        int age "nulo para conta Google"
        varchar gender "male, female, other"
        varchar password "nulo para conta Google"
        boolean two_factor "campo permission no AgentRH"
        varchar role "user ou admin"
        varchar provider "local ou google"
        varchar google_sub UK
        timestamp created_at
    }
    VACANCIES {
        bigint id PK
        bigint created_by FK
        varchar name UK
        text description "obrigatória"
        text requirements "opcional"
        text responsibilities "opcional"
        timestamp created_at
    }
    VACANCY_PHOTOS {
        bigint vacancy_id PK "e FK, uma foto por vaga"
        bytea content "JPEG, PNG ou WebP"
        varchar content_type
        timestamp updated_at
    }
    RESUMES {
        bigint id PK
        bigint user_id FK
        bigint vacancy_id FK
        bytea file "PDF ou DOCX"
        varchar file_name
        varchar content_type "application/pdf ou DOCX"
        varchar status "pending, aproved, recuse"
        text reason
        timestamp created_at
    }
```

- Uma candidatura por usuário e por vaga: restrição única em `(user_id, vacancy_id)`.
- Excluir uma vaga apaga as candidaturas dela (`ON DELETE CASCADE`). Excluir um usuário apaga as dele.
- Os valores de `status` seguem o AgentRH (`aproved`, `recuse`, `pending`) para o front não mudar.
- Novos campos em relação ao AgentRH: `provider`, `google_sub`, `file_name` e `content_type`. A coluna `pdf` virou `file`, porque o currículo pode ser PDF ou DOCX.

```mermaid
stateDiagram-v2
    [*] --> pending: POST /api/resumes
    pending --> aproved: IA aprova
    pending --> recuse: IA recusa
    aproved --> [*]
    recuse --> [*]
```

### 4.3 Autenticação e sessão

![JWT](https://img.shields.io/badge/JWT-HS256-000000?style=flat-square&logo=jsonwebtokens&logoColor=white)
![Cookies](https://img.shields.io/badge/COOKIES-HTTPONLY_%2B_SAMESITE-blue?style=flat-square)
![2FA](https://img.shields.io/badge/2FA-C%C3%93DIGO_POR_E--MAIL-purple?style=flat-square)
![OAuth](https://img.shields.io/badge/OAUTH-GOOGLE-4285F4?style=flat-square&logo=google&logoColor=white)

| Cookie | Conteúdo | Duração | Uso |
| --- | --- | --- | --- |
| `X-user_token` | JWT com `public_id` e expiração | 15 min | Acesso às rotas protegidas |
| `X-user_refresh_token` | JWT de renovação (também guardado no Redis) | 7 dias | Renovar o token de acesso |
| `X-auth2_token` | JWT temporário, só para a etapa do 2FA | 5 min | Entre a senha e o código |

Todos com `HttpOnly`, `SameSite=Strict` e `Secure` em produção. O React nunca lê o token: ele descobre quem está logado com `GET /api/users/me`.

**Cadastro com código por e-mail**

```mermaid
sequenceDiagram
    actor U as Usuário
    participant A as API
    participant R as Redis
    participant K as Kafka
    U->>A: POST /api/sender/signup-code {name, email}
    A->>R: SET email_sender:create:{email} (15 min)
    A->>K: email.send (código)
    U->>A: POST /api/users {dados + code}
    A->>R: GET e compara o código
    A->>A: valida senha, grava com BCrypt
    A-->>U: 201 + cookies de sessão
```

**Login com 2FA opcional**

```mermaid
sequenceDiagram
    actor U as Usuário
    participant A as API
    participant R as Redis
    U->>A: POST /api/auth/login {email, password}
    alt 2FA desligado
        A-->>U: 200 {auth: false} + cookies de sessão
    else 2FA ligado
        A-->>U: 200 {auth: "required"} + X-auth2_token
        U->>A: POST /api/auth/2fa/send
        A->>R: SET email_sender:auth:{email}
        U->>A: POST /api/auth/2fa/verify {code}
        A->>R: confere e apaga o código
        A-->>U: 200 + cookies de sessão
    end
```

**Login com Google**

![Status](https://img.shields.io/badge/STATUS-PREPARADO,_DESLIGADO_LOCALMENTE-orange?style=flat-square)

O fluxo é implementado, mas **fica desligado por padrão** (`GOOGLE_OAUTH_ENABLED=false`). Em ambiente local o login com Google não está disponível; ele só será ligado quando o sistema estiver na nuvem, com URL pública e credenciais reais.

| Com a flag desligada | Com a flag ligada |
| --- | --- |
| O `ClientRegistration` do Google **não é criado**, então a aplicação sobe sem `GOOGLE_CLIENT_ID` e `GOOGLE_CLIENT_SECRET` | Exige as duas variáveis e `GOOGLE_REDIRECT_URI`; sem elas a subida falha com mensagem clara |
| `GET /oauth2/authorization/google` responde `404` | Inicia o fluxo OAuth2 |
| `GET /api/auth/providers` devolve `{"google": false}` | Devolve `{"google": true}` |
| O front esconde o botão "Entrar com Google" | O front mostra o botão |

O front decide o botão por `GET /api/auth/providers` (público), e não por variável de build, para que ligar o Google na nuvem seja só mudar a configuração do back end.

Fluxo, quando ligado:

1. O front redireciona para `GET /oauth2/authorization/google`.
2. O Google autentica e volta para `/login/oauth2/code/google`.
3. O back end busca o usuário pelo e-mail verificado. Se existir, **vincula** à mesma conta; se não, cria um com `provider = google`.
4. Emite os mesmos cookies e redireciona para o front. Contas Google **não passam pelo 2FA por e-mail** e não têm troca de senha.
5. **Login x cadastro:** `?mode=login` (padrão) só entra quem já tem conta; sem conta, volta para `/login?error=google&reason=no_account` e o front avisa "Conta não encontrada". `?mode=signup` (botão "Cadastrar com Google") cria a conta. O modo viaja no `state`.
6. **Cadastro obrigatório:** conta criada pelo Google nasce sem CPF, idade e gênero, e o front leva a `/completar-cadastro`: aba 1 com os três campos (`PUT /users/me/profile`) e aba 2 para a foto (pode pular). Enquanto faltar algum, as demais telas ficam bloqueadas.

**Recuperar senha:** `POST /api/auth/password/reset-code` envia o código (válido por 8 min) e `POST /api/auth/password/reset` troca a senha.

### 4.4 Papéis e permissões

| Ação | Candidato | Admin | Admin raiz |
| --- | :---: | :---: | :---: |
| Ver vagas | ✅ | ✅ | ✅ |
| Enviar e ver as próprias candidaturas | ✅ | ✅ | ✅ |
| Criar, editar e excluir vagas | ❌ | ✅ | ✅ |
| Ver todas as candidaturas | ❌ | ✅ | ✅ |
| Listar usuários | ❌ | ✅ | ✅ |
| Promover candidato a admin | ❌ | ✅ | ✅ |
| Rebaixar admin | ❌ | ❌ | ✅ |
| Excluir conta de terceiros | ❌ | ❌ | ✅ |

Implementado com `@PreAuthorize("hasRole('ADMIN')")` nos controllers, e uma checagem extra de admin raiz nas ações da última coluna.

### 4.5 API REST

Prefixo `/api`. Respostas em JSON. Sessão por cookie, então o front usa `credentials: "include"`.

**Autenticação e conta**

| Método | Rota | Acesso | Descrição | AgentRH |
| --- | --- | --- | --- | --- |
| `POST` | `/sender/signup-code` | Público | Envia o código de cadastro `{name, email}` | `POST /sender` |
| `POST` | `/users` | Público | Cria a conta `{name, email, cpf, age, gender, password, code}` | `POST /users` |
| `GET` | `/users/me` | Logado | Dados do usuário logado | `GET /users` |
| `PATCH` | `/users/me` | Logado | Altera `age`, `gender` ou `two_factor` `{set, value}` | `PATCH /users` |
| `DELETE` | `/users/me` | Logado | Exclui a própria conta `{password}` | `DELETE /users` |
| `POST` | `/auth/login` | Público | Valida e-mail e senha. E-mail sem conta responde `404` (o front avisa e oferece criar a conta); senha errada, `401` | `GET /auth` |
| `POST` | `/auth/2fa/send` | Cookie 2FA | Envia o código de 2FA | `POST /sender/2fa` |
| `POST` | `/auth/2fa/verify` | Cookie 2FA | Confere o código e abre a sessão | `GET /auth` com `code` |
| `POST` | `/auth/refresh` | Cookie refresh | Renova o token de acesso | `PUT /auth` |
| `POST` | `/auth/logout` | Logado | Encerra a sessão e invalida o refresh | `DELETE /auth` |
| `PATCH` | `/auth/password` | Logado | Troca a senha `{password, newPassword}` | `PATCH /auth` |
| `POST` | `/auth/password/reset-code` | Público | Envia o código de recuperação `{email}` | `PATCH /sender` |
| `POST` | `/auth/password/reset` | Público | Troca a senha com o código `{email, code, newPassword}` | `PATCH /auth` com `sender` |
| `GET` | `/auth/providers` | Público | Informa quais logins externos estão ativos `{google}` | novo |
| `GET` | `/oauth2/authorization/google` | Público | Inicia o login (`?mode=login`) ou o cadastro (`?mode=signup`) com Google. `404` se `GOOGLE_OAUTH_ENABLED=false` | novo |
| `PUT` | `/users/me/profile` | Logado | Completa o cadastro: `{cpf, age, gender}`, os três obrigatórios. O CPF só entra uma vez | novo |

**Vagas**

| Método | Rota | Acesso | Descrição | AgentRH |
| --- | --- | --- | --- | --- |
| `GET` | `/vacancies` | Logado | Lista as vagas (candidato não vê `created_by`) | `GET /vancancies` |
| `GET` | `/vacancies/{id}` | Logado | Detalhe de uma vaga | `GET /vancancies` |
| `POST` | `/vacancies` | Admin | Cria `{name, description, requirements?, responsibilities?, stages?}`. Nome único. **Só a descrição é obrigatória**. `expiresAt` (opcional, ISO-8601 no futuro; vazio remove, ausente mantém) fecha a vaga para candidaturas depois da data (`422 Essa vaga já foi encerrada.`). O admin recebe `applicants` (número de candidaturas) e todos recebem `expires_at`. `stages` são as etapas do processo: sem elas valem `Triagem`, `Entrevista` e `Contratado`; a **Triagem é obrigatória** e sempre a primeira | `POST /vancancies` |
| `PATCH` | `/vacancies/{id}` | Admin | Edita os campos enviados. Texto vazio em requisitos ou responsabilidades apaga o campo | `PATCH /vancancies` |
| `PUT` | `/vacancies/{id}/photo` | Admin | Envia a foto da vaga (`multipart`, campo `file`: JPEG, PNG ou WebP, até 2 MB, conferido pelo conteúdo). Troca a anterior | novo |
| `GET` | `/vacancies/{id}/photo` | Logado | A imagem da vaga (`404` se não tiver). Fica 5 min em cache; o front força a troca com `?v=` | novo |
| `DELETE` | `/vacancies/{id}/photo` | Admin | Remove a foto | novo |
| `DELETE` | `/vacancies/{id}` | Admin | Exclui a vaga e as candidaturas dela | `DELETE /vancancies` |

**Candidaturas**

| Método | Rota | Acesso | Descrição | AgentRH |
| --- | --- | --- | --- | --- |
| `POST` | `/resumes` | Logado | Envia o currículo em PDF ou DOCX (`multipart`: `vacancyId`, `file`). Responde `201` e publica em `resume.analysis` | `POST /resumes` |
| `GET` | `/resumes/me` | Logado | Candidaturas do usuário | `GET /resumes` |
| `GET` | `/resumes` | Admin | Todas as candidaturas (filtro `status`, `vacancyId`) | `GET /resumes` com `get_all` |
| `GET` | `/resumes/{id}` | Dono ou admin | Detalhe e resultado da IA | `GET /resumes` com `id` |
| `GET` | `/resumes/{id}/file` | Dono ou admin | Baixa o arquivo (`application/pdf` ou DOCX, conforme `content_type`) | PDF em Base64 no JSON |
| `GET` | `/notifications` | Logado | O sino: `{items, unread}` com os 30 avisos mais recentes do próprio usuário | novo |
| `POST` | `/notifications/{id}/read` | Logado | Marca um aviso como lido. `404` se não existir ou for de outro usuário | novo |
| `POST` | `/notifications/read-all` | Logado | Marca todos os avisos do usuário como lidos (`204`) | novo |
| `PATCH` | `/resumes/{id}/stage` | Admin | Move o candidato **aprovado na triagem** para outra etapa da vaga (`{stage}`) e envia e-mail avisando o candidato | novo |
| `DELETE` | `/resumes/{id}` | Dono ou admin | Exclui a candidatura | `DELETE /resumes` |

**Administração**

| Método | Rota | Acesso | Descrição | AgentRH |
| --- | --- | --- | --- | --- |
| `GET` | `/admin/users` | Admin | Lista os usuários | `GET /admin` com `is_all` |
| `GET` | `/admin/users/{publicId}` | Admin | Busca um usuário | `GET /admin` |
| `PATCH` | `/admin/users/{publicId}/role` | Admin | Define o papel `{role}` | `PATCH /admin` |
| `DELETE` | `/admin/users/{publicId}` | Admin raiz | Exclui o usuário | `DELETE /admin` |

### 4.6 Mensageria com Kafka

![Kafka](https://img.shields.io/badge/KAFKA-KRaft-231F20?style=flat-square&logo=apachekafka&logoColor=white)

Dois topics, cada um com o seu consumer e o seu retry. Eles não se misturam: o consumer da IA, ao terminar, **publica** o resultado em `email.send`. Assim uma falha de SMTP não derruba uma análise já feita.

```mermaid
flowchart LR
    API[API] -->|candidatura| T1{{resume.analysis}}
    T1 --> C1[Consumer IA]
    C1 -->|resultado| T2{{email.send}}
    API -->|códigos de cadastro, 2FA e senha| T2
    T2 --> C2[Consumer e-mail]
    T1 -. falhas .-> D1{{resume.analysis.DLT}}
    T2 -. falhas .-> D2{{email.send.DLT}}
```

| Topic | Chave | Produtores | Consumer | Efeito |
| --- | --- | --- | --- | --- |
| `resume.analysis` | `resumeId` | `ResumeService` | `AnalysisConsumer` | Chama a IA, atualiza `status` e `reason`, publica o e-mail |
| `email.send` | e-mail do destinatário | `AnalysisConsumer`, `AuthService` | `EmailConsumer` | Envia o e-mail pelo SMTP |

**Mensagens (JSON)**

```json
// resume.analysis
{ "resumeId": 42 }

// email.send
{ "to": "maria@gmail.com", "subject": "Resultado da sua candidatura", "body": "<html>...</html>" }
```

A mensagem de análise leva só o `resumeId`: o consumer busca o PDF, a vaga e o candidato no banco. Isso evita trafegar o PDF pelo Kafka.

**Confiabilidade**

- **Retry:** `DefaultErrorHandler` com backoff (3 tentativas) e depois envio para o topic `*.DLT`.
- **Idempotência:** o consumer da IA ignora candidaturas que não estejam mais `pending`.
- **Ordem:** a chave `resumeId` mantém as mensagens de uma candidatura na mesma partição.
- **Resultado no banco antes do e-mail:** o status é gravado antes de publicar em `email.send`.

### 4.7 Análise por IA

![OpenAI](https://img.shields.io/badge/OPENAI-RESPONSES_API-412991?style=flat-square&logo=openai&logoColor=white)

1. O consumer lê o arquivo do banco e **extrai o texto**: Apache PDFBox para PDF e Apache POI (`XWPFDocument`) para DOCX, escolhidos por `content_type`.
2. Monta a entrada: nome e descrição da vaga, nome do candidato e texto do currículo.
3. Envia ao provedor de IA ativo com o prompt de triagem (reaproveitado de `src/config/prompt/prompt.md` do AgentRH).
4. A IA devolve uma linha no formato `decisão | assunto | HTML`, em que a decisão é `aproved` ou `recuse`.
5. O consumer separa as três partes, grava `status` e `reason` e publica o HTML em `email.send`.

Com `ENVIRONMENT=test`, a IA é trocada por uma resposta fixa no mesmo formato, e os códigos de e-mail aparecem no JSON para facilitar testes. Nesse modo nenhuma chave de IA é necessária.

**Provedor de IA: OpenAI ou Groq**

Os dois usam modelos da família GPT e expõem uma API compatível com a da OpenAI, então há uma única interface `AiProvider` com duas implementações que só mudam a URL base, a chave e o modelo.

| Provedor | Chave | URL base | Modelo (variável) |
| --- | --- | --- | --- |
| OpenAI | `OPENAI_API_KEY` | `https://api.openai.com/v1` | modelo GPT configurável (`OPENAI_MODEL`) |
| Groq | `GROQ_API_KEY` | `https://api.groq.com/openai/v1` | modelo GPT open-weight, por padrão `openai/gpt-oss-120b` (`GROQ_MODEL`) |

Regra de escolha, resolvida **uma vez na subida** da aplicação:

| `OPENAI_API_KEY` | `GROQ_API_KEY` | Provedor usado |
| :---: | :---: | --- |
| definida | definida | **OpenAI** (tem prioridade) |
| definida | ausente | OpenAI |
| ausente | definida | Groq |
| ausente | ausente | Falha na subida com mensagem clara (exceto com `ENVIRONMENT=test`) |

Uma chave vazia ou só com espaços conta como ausente. O provedor escolhido aparece no log de inicialização, sem imprimir a chave. Não há fallback em tempo de execução: se a OpenAI falhar com a chave definida, a mensagem passa pelo retry e pelo DLT do Kafka, e não troca para o Groq.

### 4.8 E-mails

| Template | Quando é enviado | Origem |
| --- | --- | --- |
| `create_account.html` | Código de cadastro | `/sender/signup-code` |
| `two_factor_authentication.html` | Código de 2FA | `/auth/2fa/send` |
| `update_password.html` | Código de recuperação de senha | `/auth/password/reset-code` |
| `resume_analysis_test.html` | Resultado da análise (modo teste) | Consumer da IA |

O resultado real da análise usa o HTML gerado pela IA. Os templates do AgentRH são reaproveitados em `resources/templates`.

### 4.9 Redis: cache e limites

![Redis](https://img.shields.io/badge/REDIS-TTL_E_CONTADORES-DC382D?style=flat-square&logo=redis&logoColor=white)

| Chave | Valor | Duração |
| --- | --- | --- |
| `email_sender:create:{email}` | Código de cadastro | 15 min |
| `email_sender:auth:{email}` | Código de 2FA | 5 min |
| `user_sender:update:{email}` | Código de recuperação de senha | 8 min |
| `refresh:{publicId}` | Refresh token vigente | 7 dias |
| `rate_limit:{ip ou token}` | Contador de requisições | 60 s |
| `global_rate_limit` | Contador global | 60 s |

**Rate limit** (`RateLimitFilter`):

- Rotas públicas (cadastro, login, envio de código) contam por **IP**; as demais, por **token**.
- Ao passar do limite, a resposta é `429 Too Many Requests`.
- Limites configuráveis em `RATE_LIMIT` e `GLOBAL_RATE_LIMIT`.
- Códigos de verificação têm no máximo **5 tentativas**.

### 4.10 Regras de validação

| Campo | Regra |
| --- | --- |
| `email` | E-mail válido terminando **exatamente** em `@gmail.com` (sem diferenciar maiúsculas; normalizado para minúsculas). No AgentRH a checagem era `"@gmail.com" in email`, que aceitava `x@gmail.com.outro.com`; aqui é comparação de sufixo. Vale para cadastro, código de cadastro, recuperação de senha, login e `ADMIN_EMAIL`. No login com Google, só entram contas `@gmail.com` com e-mail verificado |
| `password` | Mínimo de 8 caracteres, com maiúscula, minúscula e número |
| `cpf` | Exatamente 11 dígitos, único |
| `age` | 18 ou mais |
| `gender` | `male`, `female` ou `other` |
| `code` | 6 dígitos (no AgentRH eram 5) |
| `file` | PDF (`application/pdf`) ou DOCX (`application/vnd.openxmlformats-officedocument.wordprocessingml.document`), tamanho máximo configurável. O tipo é conferido pelo conteúdo (assinatura `%PDF`; ZIP com `word/document.xml`), não só pelo cabeçalho. `.doc` antigo não é aceito |
| `vacancy.name` | Único |
| `vacancy.description` | **Obrigatória**, até 5000 caracteres |
| `vacancy.stages` | Até 10 etapas de até 40 caracteres, sem repetição. A `Triagem` entra sempre em primeiro. Uma etapa com candidatos não pode ser removida |
| `vacancy.requirements`, `vacancy.responsibilities` | Opcionais (vazio vira nulo), até 5000 caracteres cada |
| `vacancy.photo` | JPEG, PNG ou WebP, até 2 MB, conferido pelo conteúdo (SVG e GIF são recusados) |

### 4.11 Padrão de erros

No AgentRH todo erro virava `501`. Aqui cada caso tem o seu código:

| Código | Quando |
| --- | --- |
| `400` | Corpo inválido ou campo fora da regra |
| `401` | Sem sessão, token expirado, credencial ou código inválido |
| `403` | Sem permissão para a ação |
| `404` | Recurso não encontrado |
| `409` | Já existe (e-mail, vaga ou candidatura duplicada) |
| `422` | Regra de negócio violada |
| `429` | Rate limit excedido |
| `500` | Erro inesperado (sem detalhes internos na resposta) |

```json
{ "status": 409, "error": "Conflict", "message": "Você já se candidatou a essa vaga.", "path": "/api/resumes" }
```

### 4.12 Configuração

| Variável | Descrição |
| --- | --- |
| `DATABASE_URL`, `DATABASE_USER`, `DATABASE_PASSWORD` | PostgreSQL |
| `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD` | Redis |
| `KAFKA_BOOTSTRAP_SERVERS` | Endereço do Kafka |
| `JWT_SECRET` | Chave de assinatura dos tokens (`sing` no AgentRH) |
| `FRONTEND_URL` | URL do front: origem liberada no CORS e destino do login com Google (`origin` no AgentRH; o nome antigo `FRONTEND_ORIGIN` ainda vale) |
| `BACKEND_URL` | Lida pelo **front** (nginx): endereço da API para onde `/api`, `/oauth2` e `/login/oauth2` são repassados (`http://api.railway.internal:8080` ou a URL pública) |
| `RATE_LIMIT`, `GLOBAL_RATE_LIMIT` | Limites por minuto |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Admin raiz criado na primeira execução (`email_user` e `password_user`) |
| `MAIL_HOST`, `MAIL_PORT`, `MAIL_USER`, `MAIL_PASSWORD` | SMTP |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | IA via OpenAI. Tem prioridade se a chave existir |
| `GROQ_API_KEY`, `GROQ_MODEL` | IA via Groq. Usada quando não há `OPENAI_API_KEY` ([seção 4.7](#47-análise-por-ia)) |
| `MAX_UPLOAD_MB` | Tamanho máximo do currículo |
| `GOOGLE_OAUTH_ENABLED` | `false` por padrão. Liga o login com Google; só mude na nuvem |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | Credenciais do Google. Só são lidas com `GOOGLE_OAUTH_ENABLED=true` |
| `ENVIRONMENT` | `test` troca a IA por resposta fixa e expõe os códigos |

### 4.13 Correções em relação ao AgentRH

Problemas encontrados lendo o código original, que **não** devem ser repetidos:

| # | Problema no AgentRH | Correção no RhHub |
| --- | --- | --- |
| 1 | `GET` e `DELETE` recebem corpo JSON, que navegadores não enviam | Rotas de recurso e `POST` para ações |
| 2 | Todo erro responde `501` | Códigos HTTP corretos ([4.11](#411-padrão-de-erros)) |
| 3 | A checagem de admin em `dependences/util.py` compara `self.user != "admin"` (um `dict` com uma `str`) e `required == "*"` (com uma lista), então **nunca bloqueia** `/admin`. `GET /admin` lista usuários para qualquer logado | `@PreAuthorize` em todas as rotas de administração |
| 4 | O login sem 2FA usa `token_auth`, que só existe no ramo do cookie, e quebra | Fluxo único que emite os cookies de sessão |
| 5 | O refresh lê `payload["expire"]`, que o token de refresh não tem (ele só guarda `created_at`), e ainda exige que o token de acesso **não** esteja expirado | Refresh com expiração própria, validado contra o token guardado no Redis |
| 6 | Cookie `X-user_refresh-token` (com hífen) em `/users` e `X-user_refresh_token` nas outras rotas | Um só nome, com underscore |
| 7 | `DELETE /vancancies` chama `update` antes de excluir | Exclusão direta por `id` |
| 8 | `sender_update` passa um objeto no lugar do e-mail e troca o nome por `replace` no HTML | Busca por e-mail e templates com variáveis |
| 9 | O consumer faz `resume.decode("utf-8")` em bytes de PDF, o que falha em PDFs reais | Extração de texto com PDFBox (PDF) e POI (DOCX) |
| 10 | Rate limit: quando o contador é igual ao limite, a requisição passa | Comparação com `>=` |
| 11 | Código de 5 dígitos, sem limite de tentativas | 6 dígitos e no máximo 5 tentativas |

---

## 5. Front end

![React](https://img.shields.io/badge/REACT-19-61DAFB?style=flat-square&logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/VITE-8-646CFF?style=flat-square&logo=vite&logoColor=white)
![Router](https://img.shields.io/badge/REACT_ROUTER-7-CA4245?style=flat-square&logo=reactrouter&logoColor=white)
![shadcn](https://img.shields.io/badge/SHADCN%2FUI-BASE_UI-000000?style=flat-square&logo=shadcnui&logoColor=white)

Código em `src/frontend`. Hoje roda sobre uma **API simulada** (`src/lib/api.ts`), em que cada função documenta a rota real. Qualquer e-mail, senha e código são aceitos, e e-mails com `admin` entram como administrador.

### 5.1 Funcionalidades por módulo

#### Autenticação

| Funcionalidade | Status | Detalhe |
| --- | --- | --- |
| Login com e-mail e senha | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | `POST /auth/login` |
| Login com Google | ![pronto](https://img.shields.io/badge/-pronto_(simulado)-brightgreen?style=flat-square) | Hoje entra direto; no real redireciona para o Google |
| Verificação em duas etapas | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | Campo de 6 dígitos (`InputOTP`) |
| Cadastro com código por e-mail | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | Duas etapas: dados e código |
| Esqueci a senha | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | Diálogo com e-mail, código e nova senha |
| Sair | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | Menu do usuário |
| Renovação automática da sessão | ![integrar](https://img.shields.io/badge/-integrar-yellow?style=flat-square) | Ao receber `401`, chamar `POST /auth/refresh` e repetir a requisição |
| Validação de senha em tempo real | ![ideia](https://img.shields.io/badge/-sugest%C3%A3o-lightgrey?style=flat-square) | Indicador das regras ao digitar |

#### Painel

| Funcionalidade | Status |
| --- | --- |
| Saudação com cena 3D | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Números: vagas abertas, candidaturas, em análise, aprovadas | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Candidaturas recentes com status | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Atualização automática enquanto há análise em andamento | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |

#### Vagas

| Funcionalidade | Perfil | Status |
| --- | --- | --- |
| Listar vagas em cartões, com a foto de capa (ou um fundo com ícone) | Todos | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Buscar por nome, descrição, requisitos ou responsabilidades | Todos |
| Ver os detalhes: sobre a vaga, requisitos e responsabilidades separados (listas) | Todos | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Candidatar-se enviando PDF | Todos | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Ver o status quando já se candidatou | Todos | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Criar vaga (descrição obrigatória; requisitos, responsabilidades e foto opcionais) | Admin | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Editar vaga | Admin | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Excluir vaga (com confirmação) | Admin | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Paginação | Todos | ![ideia](https://img.shields.io/badge/-sugest%C3%A3o-lightgrey?style=flat-square) |

#### Minhas candidaturas

| Funcionalidade | Status | Detalhe |
| --- | --- | --- |
| Tabela com vaga, arquivo, data e status | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | |
| Ver o resultado da IA | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | Desabilitado enquanto `pending` |
| Baixar o PDF enviado | ![integrar](https://img.shields.io/badge/-integrar-yellow?style=flat-square) | Trocar o Base64 por `GET /resumes/{id}/pdf` |
| Excluir candidatura | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | Com confirmação |
| Atualização automática do status | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | Consulta a cada 2 s enquanto houver `pending` |

#### Perfil

| Funcionalidade | Status |
| --- | --- |
| Ver nome, e-mail, CPF, papel e forma de login | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Editar idade e gênero | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Ligar e desligar o 2FA | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Trocar a senha (contas locais) | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Excluir a conta com confirmação de senha | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Completar CPF e idade em contas Google | ![back](https://img.shields.io/badge/-depende_do_back_end-orange?style=flat-square) |

#### Administração

| Funcionalidade | Status | Detalhe |
| --- | --- | --- |
| Listar usuários com papel e forma de login | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | |
| Tornar admin e remover admin | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | Só o admin raiz rebaixa; esconder a ação para os demais |
| Excluir usuário | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | Só o admin raiz; com confirmação |
| Ver todas as candidaturas | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | |
| Filtrar por status | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) | Todas, em análise, aprovado, recusado |
| Filtrar por vaga | ![ideia](https://img.shields.io/badge/-sugest%C3%A3o-lightgrey?style=flat-square) | |

### 5.2 Mapa de telas e rotas

| Rota | Tela | Acesso |
| --- | --- | --- |
| `/login` | Entrar, 2FA e recuperar senha | Público |
| `/cadastro` | Criar conta | Público |
| `/` | Painel | Logado |
| `/vagas` | Vagas | Logado |
| `/candidaturas` | Minhas candidaturas | Logado |
| `/perfil` | Perfil (dados, segurança, conta) | Logado |
| `/admin/usuarios` | Gestão de usuários | Admin |
| `/admin/candidaturas` | Todas as candidaturas | Admin |

Quem está logado e abre `/login` vai para `/`; quem não está logado vai para `/login`; um candidato em rota de admin volta para `/`.

### 5.3 Matriz tela × endpoint

| Tela | Endpoints usados |
| --- | --- |
| Login | `POST /auth/login`, `POST /auth/2fa/send`, `POST /auth/2fa/verify`, `GET /oauth2/authorization/google`, `POST /auth/password/reset-code`, `POST /auth/password/reset` |
| Cadastro | `POST /sender/signup-code`, `POST /users` |
| Painel | `GET /vacancies`, `GET /resumes/me` |
| Vagas | `GET /vacancies`, `GET /resumes/me`, `POST /resumes`, `POST` `PATCH` `DELETE /vacancies` (admin) |
| Minhas candidaturas | `GET /resumes/me`, `GET /vacancies`, `GET /resumes/{id}/pdf`, `DELETE /resumes/{id}` |
| Perfil | `GET /users/me`, `PATCH /users/me`, `PATCH /auth/password`, `DELETE /users/me` |
| Admin: usuários | `GET /admin/users`, `PATCH /admin/users/{id}/role`, `DELETE /admin/users/{id}` |
| Admin: candidaturas | `GET /resumes`, `GET /vacancies`, `GET /admin/users` |
| Layout | `GET /users/me`, `POST /auth/logout` |

### 5.4 Recursos transversais

| Recurso | Status |
| --- | --- |
| Tema escuro com tokens semânticos do shadcn | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Layout responsivo com barra lateral recolhível | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Elementos 3D (three.js) nas telas de entrada e no painel | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Avisos (toast) de sucesso e erro | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Estados de carregamento (skeleton e spinner) e de lista vazia | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Rotas protegidas por sessão e por papel | ![pronto](https://img.shields.io/badge/-pronto-brightgreen?style=flat-square) |
| Tratamento do `429` (rate limit) com mensagem própria | ![integrar](https://img.shields.io/badge/-integrar-yellow?style=flat-square) |
| Tema claro | ![ideia](https://img.shields.io/badge/-sugest%C3%A3o-lightgrey?style=flat-square) |

---

## 6. Integração front e back

![Status](https://img.shields.io/badge/STATUS-INTEGRADO-brightgreen?style=flat-square)

O front usa a API real. `src/frontend/src/lib/api.ts` faz `fetch` em `/api` com `credentials: "include"`; não existe mais a API simulada.

| Ponto | Como é |
| --- | --- |
| Mesmo domínio | O nginx do front repassa `/api`, `/oauth2` e `/login/oauth2` para o back end, lendo `BACKEND_URL`. Por isso os cookies `SameSite=Strict` funcionam. Sem `BACKEND_URL` o front sobe sozinho, sem `/api` |
| URLs | Front: `BACKEND_URL`. Back end: `FRONTEND_URL` (CORS e retorno do login com Google). Ver a seção 4.12 |
| Renovação | Um `401` chama `POST /api/auth/refresh` uma vez e repete a requisição. Se o refresh também falha, o app volta para o login |
| Nomes | `vacancy_id` e `/vacancies` (a grafia `vancancie` do AgentRH saiu); `two_factor` no lugar de `permission` |
| Arquivos | Currículo em PDF ou DOCX (campo `file`, até 5 MB); o download usa `GET /api/resumes/{id}/file`, sem Base64 |
| Foto de perfil | `PUT/GET/DELETE /api/users/me/photo` (JPEG, PNG ou WebP, até 2 MB); aparece no perfil e nos avatares do layout |
| Login com Google | O botão só aparece se `GET /api/auth/providers` devolver `google: true`; o clique leva a `/oauth2/authorization/google`. Contas do Google nascem sem CPF: o perfil deixa informá-lo uma única vez |
| 2FA e códigos | O código vem só por e-mail. A tela não mostra mais o código |
| Papel de admin | Lido de `GET /api/users/me`. Rebaixar e excluir contas é só do admin raiz: a API responde `403` e a tela mostra a mensagem |
| Senha | Trocar a senha encerra as sessões: o app volta ao login |

---

## 7. Infraestrutura

```mermaid
flowchart LR
    subgraph Docker[docker compose]
        FE[front<br/>nginx :9000]
        BE[backend<br/>Spring Boot :8080]
        PG[(postgres)]
        RD[(redis)]
        KF[(kafka<br/>KRaft)]
    end
    FE -->|/api| BE
    BE --> PG
    BE --> RD
    BE --> KF
```

| Serviço | Imagem | Observação |
| --- | --- | --- |
| `front` | `Dockerfile` da raiz (Node para o build, nginx para servir) | Porta 9000 |
| `backend` | Imagem do Spring Boot | Consumers no mesmo app |
| `postgres` | `postgres:16` | O AgentRH não incluía o banco no Compose |
| `redis` | `redis:alpine` | |
| `kafka` | `apache/kafka` em modo KRaft | Sem Zookeeper. Topics criados na subida |

O `Dockerfile` da raiz é o do front: é o que o Railway usa por padrão. Os outros serviços apontam para o próprio arquivo (`Dockerfile.Api`, `Dockerfile.Consumer`, `Dockerfile.kafka`), pelo `railway.*.json` ou pela variável `RAILWAY_DOCKERFILE_PATH`. Não há `railway.json` na raiz: um arquivo assim valeria para todos os serviços e passaria por cima do que cada um escolhe no painel.

### 7.0 Cache (Redis, cache-aside)

Pacote `br.rhhub.infra.cache`. Os decoradores `CachedUserRepository`, `CachedVacancyRepository`, `CachedResumeRepository` e `CachedNotificationRepository` são `@Primary` e envolvem os adaptadores SQL; o `QueryCache` faz a leitura (cache → banco → grava com TTL) e a invalidação, sobre um `CacheStore` (`RedisCacheStore` em produção).

| Leitura em cache | Chave | TTL | Invalidação |
| --- | --- | --- | --- |
| `UserRepository.findIdentityByPublicId` (papel, id, nome: usada por `WebSupport.actor` em toda requisição autenticada) | `cache:user:identity:{publicId}` | 5 min | `save` e `deleteByPublicId` |
| `VacancyRepository.findAll` e `findById` | `cache:vacancy:all`, `cache:vacancy:id:{id}` | 5 min | `save`/`deleteById` da vaga; `create`/`deleteById` de candidatura (contador `applicants`); apagar usuário |
| `NotificationRepository.findByUser` e `countUnread` | `cache:notif:{userId}:list:{n}`, `cache:notif:{userId}:unread` | 60 s | `create`, `markRead`, `markAllRead`, apagar usuário |

Regras do desenho:

- **Fora do cache:** candidaturas (status muda sempre; arquivo até 5 MB), fotos, e qualquer leitura que precise do hash da senha. `User.withoutCredentials()` garante que a identidade em cache não leva o hash nem o id do Google, e o método `findIdentityByPublicId` não deve ser usado para depois gravar o usuário.
- **Resiliência:** operação do cache com mais de 300 ms ou com erro vira "não achei" e a leitura vai ao banco; após uma falha o cache fica pausado por 30 s. Invalidar não respeita a pausa (é o que evita dado velho).
- **Resultado vazio** (não encontrado) não é guardado; lista vazia é.
- **Invalidação por prefixo** usa `SCAN` (nunca `KEYS`), em lotes de 100.
- **Janela de corrida:** como em todo cache-aside, uma leitura que começou antes de uma escrita pode regravar o valor velho logo depois da invalidação. O TTL curto limita isso a, no máximo, 5 min (60 s nos avisos).
- **Chave de desligar:** `CACHE_ENABLED=false` remove os decoradores (`@ConditionalOnProperty cache.enabled`).

Testes: `QueryCacheTest` e `CachedRepositoriesTest` (unit, com `MemoryCacheStore`), e `RedisCacheStoreIntegrationTest` (integration, Redis real, inclusive a remoção por prefixo com 250 chaves).

### 7.1 Testes e CI

Os testes do back end ficam em `src/backend/test` e têm **quatro categorias**, marcadas por tags do JUnit 5 (anotações em `br.rhhub.testing`). Todos rodam com `ENVIRONMENT=test` (configurado no `maven-surefire-plugin`): `AppProperties.isTest()` faz os códigos de verificação voltarem na resposta, troca a IA por `FixedAiProvider` (sempre aprovado) e desliga o `Secure` dos cookies, então nenhum teste depende de e-mail nem de chave externa.

| Categoria | Anotação | Escopo | Precisa de | Testes |
| --- | --- | --- | --- | --- |
| Unit | `@UnitTest` | Domínio, serviços com repositórios falsos (`Fakes`), validações, templates de e-mail, propriedades | Nada (memória) | 132 |
| Integration | `@IntegrationTest` | Uma peça real por vez: repositórios SQLite e PostgreSQL (`RepositoryContract`), `TableCreator`, Redis, Kafka embarcado, clientes HTTP contra servidor local | PostgreSQL e Redis só se estiverem de pé (senão o teste é pulado) | 83 |
| Functional | `@FunctionalTest` | A API HTTP inteira (`WebApiTest`, `GoogleCallbackTest`) e o fluxo candidatura → Kafka → IA → e-mail (`AnalysisFlowIntegrationTest`) | Nada externo | 33 |
| Live | `@LiveTest` | Groq e n8n/Gmail **de verdade** (gasta cota, envia e-mail) | Chaves no ambiente | 3 |

```bash
mvn test                          # unit + integration + functional (live fica de fora)
mvn test -Pcategory-unit
mvn test -Pcategory-integration
mvn test -Pcategory-functional
mvn test -Pcategory-live          # opt-in
```

O `pom.xml` define a propriedade `test.groups` (vazia: tudo) e `test.excluded` (padrão `live`); cada perfil `category-*` seleciona uma tag. O `RepositoryContract` é abstrato: a tag da classe-base vale para `SqliteRepositoryTest` e `PostgresRepositoryTest`.

**Pasta `.github`**

| Arquivo | Função |
| --- | --- |
| `workflows/ci.yml` | Um job por categoria no back end (`unit`, `integration` com PostgreSQL 16 e `redis-server`, `functional`), todos com `ENVIRONMENT=test`; mais lint e build do front, conferência `Dockerfile` = `Dockerfile.front` e build das quatro imagens. Os relatórios do surefire sobem como artefato quando algo falha |
| `PULL_REQUEST_TEMPLATE.md` | Checklist de PR: categoria do teste, lint, Dockerfiles idênticos, documentação |
| `ISSUE_TEMPLATE/` | Formulários de bug e de sugestão; issues em branco desligadas |
| `dependabot.yml` | Atualizações semanais de Maven e npm, mensais de Actions e Docker |
| `CODEOWNERS` | Revisor padrão de cada pasta |
| `CONTRIBUTING.md` | Como rodar, onde pôr um teste novo e o padrão de commits |

---

## 8. Roadmap

- [x] Front end com autenticação, vagas, candidaturas, perfil e admin (API simulada)
- [x] Dockerfile do front end e deploy
- [x] E-mail pelo workflow `gmail` do n8n (webhook com JWT), com envio real confirmado
- [x] Back end: projeto Spring Boot, banco assíncrono (PostgreSQL ou SQLite) e tabelas criadas por classes Java (sem Flyway)
- [ ] Autenticação: cadastro com código, login, cookies JWT, refresh e logout
- [ ] 2FA por e-mail e recuperação de senha
- [ ] Login com Google (OAuth2): implementar atrás da flag `GOOGLE_OAUTH_ENABLED` (desligada localmente)
- [ ] Ligar o Google OAuth na nuvem (credenciais, URI de redirecionamento, flag)
- [ ] CRUD de vagas e controle de papéis
- [ ] Upload de candidaturas e download do PDF
- [x] Kafka: topics `resume.analysis` e `email.send` (3 partições), retry, DLT e tabela `dead_letters` (falta testar contra o Kafka do Railway)
- [x] Análise por IA com leitura de PDF e DOCX, e escolha de provedor (OpenAI ou Groq); validada com o Groq de verdade
- [ ] Rate limit com Redis (a conexão e o `RedisStore` já existem; falta o filtro)
- [ ] Docker Compose completo (front, back, Postgres, Redis, Kafka)
- [ ] Testes unitários, de integração (Testcontainers) e funcionais
- [ ] Trocar a API simulada do front pela real

---

## 9. Pontos em aberto

1. **CPF em contas Google:** o Google não fornece CPF, idade nem gênero. O front mostra "Não informado" e não deixa editar o CPF. É preciso um endpoint para completar o cadastro.
2. ~~**Tipos de arquivo**~~ **Decidido:** PDF e DOCX (`.doc` antigo fica de fora).
3. ~~**E-mail**~~ **Decidido:** só `@gmail.com`, sem o mínimo de 8 caracteres do AgentRH.
8. **Google OAuth na nuvem:** o código fica pronto, mas desligado por padrão. Falta, quando houver URL pública, criar as credenciais no Google Cloud, cadastrar a URI de redirecionamento e ligar `GOOGLE_OAUTH_ENABLED=true` ([seção 4.3](#43-autenticação-e-sessão)).
4. **Duração do token de acesso:** 15 minutos com refresh (proposto) ou 7 dias, como no original?
5. **Vários admins raiz:** hoje só um (`ADMIN_EMAIL`). Vale permitir mais de um?
6. **Reenvio de código:** limite de reenvios por e-mail e por IP.
7. **Paginação** de vagas e de candidaturas no admin, quando houver volume.

## Notificações (o sino)

Avisos dentro do app, gravados na tabela `notifications` (por usuário, com `is_read` e um `link` para a tela do assunto). O front consulta `GET /notifications` ao abrir, a cada 30 s e quando a aba volta ao foco; o número do sino é `unread` e o clique marca como lido e leva ao `link`.

| Evento | Quem recebe | Aviso |
|---|---|---|
| Candidato envia currículo | Todos os administradores | Nova candidatura |
| Análise da IA termina (depois do e-mail ser enfileirado) | O candidato | Aprovado na triagem / Resultado da triagem |
| Admin move o candidato de etapa | O candidato | Sua candidatura avançou |

Gravar um aviso nunca derruba o fluxo que o originou: se falhar, o erro vai para o log e o resto segue.
