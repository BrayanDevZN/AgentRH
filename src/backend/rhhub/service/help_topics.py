"""O manual do RhHub, um texto por assunto, mostrado pelo assistente como está. Ao mudar uma tela ou uma regra,
atualize o texto dela aqui."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Page:
    """Uma tela para o cartão de redirecionamento. `requires`: "admin", ou "resumes" (admin ou quem tem a permissão de
    candidaturas em alguma empresa)."""

    id: int
    title: str
    path: str
    requires: str | None = None


HOME = Page(1, "Visão geral", "/")
VACANCIES = Page(2, "Explorar vagas", "/vagas")
RECOMMENDATIONS = Page(3, "Vagas para você", "/recomendacoes")
COMPANIES = Page(4, "Empresas", "/empresas")
SAVED_RESUMES = Page(5, "Meus currículos", "/curriculos")
INVITES = Page(6, "Convites", "/convites")
APPLICATIONS = Page(7, "Minhas candidaturas", "/candidaturas")
PROFILE = Page(8, "Meu perfil", "/perfil")
CANDIDATES = Page(9, "Buscar candidatos", "/buscar-candidatos", "resumes")
RECEIVED = Page(10, "Candidaturas recebidas", "/admin/candidaturas", "resumes")
USERS = Page(11, "Gerenciar usuários", "/admin/usuarios", "admin")


@dataclass(frozen=True)
class Topic:
    about: str  # para o modelo escolher a chave
    page: Page
    text: str


TOPICS: dict[str, Topic] = {
    "overview": Topic("what RhHub is and what can be done in it", HOME, """**O que é o RhHub**

É uma plataforma de recrutamento com IA.

- **Para quem procura vaga:** guardar currículos, explorar vagas, receber recomendações, se candidatar e acompanhar o resultado.
- **Para quem contrata:** cadastrar a empresa, publicar vagas, montar a equipe, analisar candidaturas e buscar candidatos.

O assistente cria e edita currículos, procura vagas, envia candidaturas e tira dúvidas. O menu lateral leva a cada seção."""),

    "create_resume": Topic("how to register, create, rename, download or delete a saved resume", SAVED_RESUMES, """**Meus currículos**

1. Abra **Meus currículos** e clique em **Novo currículo**.
2. Dê um nome para reconhecê-lo depois e envie o arquivo (PDF ou DOCX, até 5 MB).
3. Clique em **Salvar currículo**.

Você pode guardar até **10 currículos**. No menu de ações de cada um dá para **baixar**, **renomear** ou **excluir**. Excluir um currículo salvo não muda as candidaturas já enviadas com ele.

Também dá para pedir aqui no assistente que crie um currículo em PDF ou altere o conteúdo de um existente."""),

    "find_vacancies": Topic("how to search, filter and see vacancies", VACANCIES, """**Explorar vagas**

1. Abra **Explorar vagas**.
2. Use o campo **Buscar vagas** e os filtros de nicho e modelo de trabalho. **Limpar filtros** volta tudo.
3. Clique em **Ver detalhes** para ler descrição, requisitos e responsabilidades.

Vagas com o prazo encerrado não recebem candidaturas."""),

    "recommendations": Topic("how to get vacancies recommended by AI from a resume", RECOMMENDATIONS, """**Vagas para você**

1. Abra **Vagas para você** e escolha um currículo salvo.
2. Se quiser, filtre por nicho, modelo de trabalho e local, e escreva suas preferências (a IA leva em conta).
3. Faça a busca: a IA avalia as vagas mais parecidas e mostra as que servem.
4. Em cada uma, use **Ver vaga** ou **Candidatar-se**.

Há a opção **Enviar meu currículo para todas as vagas aprovadas**. Sem ela, nada é enviado sem a sua escolha. As buscas ficam em **Minhas buscas**."""),

    "apply": Topic("how to apply to a vacancy", VACANCIES, """**Como se candidatar**

1. Abra a vaga em **Explorar vagas** e clique em **Candidatar-se**.
2. Escolha um currículo salvo (ou cadastre outro na hora).
3. Clique em **Enviar candidatura**.

A IA analisa o currículo em segundo plano e você recebe o resultado por e-mail. Só é possível se candidatar uma vez a cada vaga, e vagas encerradas não aceitam candidaturas. Aqui no assistente você também pode pedir: "me candidata na vaga X"."""),

    "applications": Topic("how to follow the status of one's applications or delete one", APPLICATIONS, """**Minhas candidaturas**

Em **Minhas candidaturas** aparece cada currículo enviado, com o status:

- **Em análise:** a IA ainda está avaliando.
- **Aprovada:** passou da triagem e segue nas etapas da vaga.
- **Não aprovada:** não passou.

Ali dá para ver o resultado da análise, baixar o arquivo e excluir a candidatura."""),

    "invites": Topic("job invitations received from companies", INVITES, """**Convites**

Empresas podem encontrar o seu currículo salvo e convidar você para uma vaga.

- **Aceitar:** você se candidata com aquele currículo, já **sem a triagem da IA**, na etapa seguinte.
- **Recusar:** nada é enviado.

Manter os currículos salvos é o que permite que as empresas encontrem você."""),

    "create_company": Topic("how to register a company", COMPANIES, """**Como cadastrar uma empresa**

1. Abra **Empresas** e clique em **Cadastrar empresa**.
2. Preencha nome, CNPJ, nicho e os demais dados. A logo é opcional (JPEG, PNG ou WebP, até 2 MB).
3. Salve.

Quem cadastra vira a **dona** da empresa, com todas as permissões. Nome e CNPJ não podem repetir os de outra empresa."""),

    "company_team": Topic("how to invite employees, set permissions, accept a company invitation or leave", COMPANIES, """**Equipe da empresa**

1. Abra **Empresas**, entre na empresa e vá à aba **Equipe**.
2. Em **Convidar funcionário**, informe o e-mail @gmail.com, marque as permissões e envie. A pessoa precisa ter uma conta com esse e-mail.
3. Quem foi convidado aceita ou recusa na tela **Empresas**.

Permissões:

- **Vagas:** criar, editar e excluir as vagas.
- **Candidaturas:** ver e baixar currículos, mover candidatos de etapa e buscar candidatos.
- **Equipe:** convidar, mudar permissões e remover membros.
- **Empresa:** editar os dados e a logo.

Só dá para conceder permissões que você tem. A dona não pode ser removida."""),

    "edit_company": Topic("how to edit or delete a company", COMPANIES, """**Editar ou excluir uma empresa**

Abra **Empresas** e entre na empresa.

- **Editar:** precisa da permissão **Empresa**.
- **Excluir:** só a dona (ou um administrador). Apaga também as vagas, as candidaturas e a equipe, e não dá para desfazer."""),

    "manage_vacancies": Topic("how to publish, edit or delete a vacancy (hiring side)", VACANCIES, """**Publicar e gerenciar vagas**

É preciso ter uma empresa e a permissão **Vagas** nela.

1. Abra **Explorar vagas** e clique em **Nova vaga**.
2. Escolha a empresa e preencha. Só a descrição é obrigatória além do nome, mas a IA usa tudo para avaliar os currículos. Vaga presencial ou híbrida precisa de estado e cidade.
3. Se quiser, defina as etapas do processo (a Triagem é sempre a primeira) e o prazo.

Para mudar, use **Editar** ou **Excluir** no menu da vaga. Excluir apaga também as candidaturas. Uma etapa com candidatos não pode ser removida."""),

    "review_applications": Topic("how a company sees applications and moves candidates between stages", RECEIVED, """**Analisar candidaturas**

É preciso ter a permissão **Candidaturas** na empresa.

1. Abra **Candidaturas recebidas** (ou a aba **Candidaturas** dentro da empresa).
2. Filtre por vaga e status.
3. Veja o resultado da análise da IA, baixe o currículo e mova os aprovados para a próxima etapa."""),

    "search_candidates": Topic("how a company searches resumes and invites candidates", CANDIDATES, """**Buscar candidatos**

É preciso ter a permissão **Candidaturas** na empresa.

1. Abra **Buscar candidatos** e escolha a empresa e a vaga.
2. Clique em **Buscar candidatos**: a IA mostra os currículos salvos que servem para a vaga.
3. Clique em **Ver** para conferir e em **Convidar** para chamar a pessoa."""),

    "profile": Topic("how to change one's name and personal data", PROFILE, """**Meu perfil**

Em **Meu perfil**, aba **Dados**, você muda o nome e a foto e completa o cadastro. O e-mail não muda, e o CPF só pode ser informado uma vez."""),

    "security": Topic("password change or recovery, two step verification and account deletion", PROFILE, """**Senha, segurança e conta**

Em **Meu perfil**:

- Aba **Segurança:** ligue a **verificação em duas etapas** (um código vai para o seu e-mail ao entrar) ou altere a senha (mínimo de 8 caracteres, com maiúscula, minúscula e número). Ali também há **Esqueceu a senha?**.
- Aba **Conta:** **Excluir conta** apaga a conta e todas as candidaturas, sem volta."""),

    "manage_users": Topic("how a system administrator manages accounts", USERS, """**Gerenciar usuários** (só administradores do sistema)

Em **Gerenciar usuários** dá para promover administradores e excluir contas. Excluir apaga também as candidaturas da pessoa."""),
}
