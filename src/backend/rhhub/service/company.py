"""Empresas: qualquer pessoa logada cadastra uma e vira a dona; a dona convida funcionários e define o que cada um pode.

Permissões (CompanyPermission): vacancies, resumes, members e company. O dono tem todas e nunca as perde. Um
administrador do sistema pode tudo em qualquer empresa. Quem tem `members` só concede permissões que ele mesmo tem.
"""

from __future__ import annotations

import dataclasses

import exceptions as ex
from logs import log as _log
from repository.database.models import Company, CompanyInvitation, CompanyMember, User

from . import permissions as perms
from . import rules
from .permissions import ALL_PERMISSIONS, CompanyPermission
from .photo import validate_photo

log = _log.getChild("service.company")
P = CompanyPermission


class CompanyAccess:
    """Quem pode o quê dentro de uma empresa (também usado pelas vagas e pelas candidaturas)."""

    def __init__(self, company_member_aside):
        self.members = company_member_aside

    async def membership(self, actor: User, company_id: int | None) -> CompanyMember | None:
        if company_id is None or actor.id is None:
            return None
        return await self.members.find(company_id, actor.id)

    async def permissions(self, actor: User, company_id: int | None) -> frozenset:
        if actor.is_admin and company_id is not None:
            return ALL_PERMISSIONS
        member = await self.membership(actor, company_id)
        if member is None:
            return frozenset()
        return ALL_PERMISSIONS if member.owner else perms.split(member.permissions)

    async def can(self, actor: User, company_id: int | None, permission: CompanyPermission) -> bool:
        return permission in await self.permissions(actor, company_id)

    async def require(self, actor: User, company_id: int | None, permission: CompanyPermission, message: str) -> None:
        if not await self.can(actor, company_id, permission):
            log.warning("%s sem a permissão %s na empresa %s", actor.email, permission.value, company_id)
            raise ex.Forbidden(message)

    async def company_ids_with(self, actor: User, permission: CompanyPermission) -> set[int]:
        """As empresas em que a pessoa é membro com essa permissão (o admin do sistema é tratado à parte)."""
        return {m.company_id for m in await self.members.find_by_user(actor.id) if perms.member_can(m, permission)}


@dataclasses.dataclass(frozen=True)
class CompanyInfo:
    """A empresa com o que a tela mostra além dos dados dela."""

    company: Company
    members: int
    vacancies: int
    has_photo: bool


@dataclasses.dataclass(frozen=True)
class CompanyView:
    info: CompanyInfo
    permissions: frozenset | None  # None: a pessoa não é da empresa
    owner: bool = False
    member: bool = False  # faz parte da equipe (o admin de fora tem permissões, mas não é membro)


@dataclasses.dataclass(frozen=True)
class MemberView:
    member: CompanyMember
    user: User
    permissions: frozenset


@dataclasses.dataclass(frozen=True)
class InvitationView:
    invitation: CompanyInvitation
    company_name: str | None
    permissions: frozenset


class CompanyService:
    def __init__(self, company_aside, company_member_aside, company_invitation_aside, company_photo_aside, user_aside,
                 vacancy_aside, notifier, access: CompanyAccess, indexing=None):
        self.indexing = indexing  # tira as vagas da empresa do Qdrant quando ela é excluída
        self.companies, self.members, self.invitations = company_aside, company_member_aside, company_invitation_aside
        self.photos, self.users, self.vacancies = company_photo_aside, user_aside, vacancy_aside
        self.notifier, self.access = notifier, access

    # ---- empresa ----
    async def create(self, actor: User, name, cnpj, niche, description, website, location, instagram=None) -> Company:
        clean = rules.company_name(name)
        digits, niche_ = rules.cnpj(cnpj), rules.niche(niche)
        if await self.companies.exists_by_name(clean):
            raise ex.Conflict("Já existe uma empresa com esse nome.")
        if await self.companies.exists_by_cnpj(digits):
            raise ex.Conflict("Já existe uma empresa com esse CNPJ.")
        company = await self.companies.save(Company(
            name=clean, cnpj=digits, niche=niche_, description=rules.company_description(description),
            website=rules.website(website), location=rules.location(location), instagram=rules.instagram(instagram),
            created_by=actor.id))
        await self.members.add(company.id, actor.id, True, ALL_PERMISSIONS)
        log.info("Empresa criada: %s (id=%s) por %s", company.name, company.id, actor.email)
        return company

    async def search(self, query: str | None = None, niche: str | None = None) -> list[Company]:
        return await self.companies.search(query, niche)

    async def niches(self) -> list[str]:
        return await self.companies.niches()

    async def get(self, id_: int) -> Company:
        company = await self.companies.find_by_id(id_)
        if company is None:
            raise ex.NotFound("Empresa não encontrada.")
        return company

    async def describe(self, company: Company) -> CompanyInfo:
        return CompanyInfo(company, await self.companies.count_members(company.id),
                           await self.companies.count_vacancies(company.id), await self.photos.exists(company.id))

    async def describe_all(self, companies: list[Company]) -> list[CompanyInfo]:
        return [await self.describe(c) for c in companies]

    async def view(self, actor: User, company: Company) -> CompanyView:
        member = await self.access.membership(actor, company.id)
        granted = await self.access.permissions(actor, company.id)
        return CompanyView(await self.describe(company), granted if (member or actor.is_admin) else None,
                           bool(member and member.owner), member is not None)

    async def mine(self, actor: User) -> list[CompanyView]:
        result = []
        for m in await self.members.find_by_user(actor.id):
            company = await self.companies.find_by_id(m.company_id)
            if company is not None:
                result.append(CompanyView(await self.describe(company),
                                          ALL_PERMISSIONS if m.owner else perms.split(m.permissions), m.owner, True))
        return result

    async def update(self, actor: User, id_: int, name=None, cnpj=None, niche=None, description=None, website=None,
                     location=None, instagram=None) -> Company:
        """Campos nulos ficam como estão; texto vazio em descrição, site, Instagram e localização apaga o campo."""
        current = await self.get(id_)
        await self.access.require(actor, id_, P.COMPANY, "Você não pode editar os dados dessa empresa.")
        new_name = current.name if name is None else rules.company_name(name)
        new_cnpj = current.cnpj if cnpj is None else rules.cnpj(cnpj)
        if new_name.lower() != current.name.lower() and await self.companies.exists_by_name(new_name):
            raise ex.Conflict("Já existe uma empresa com esse nome.")
        if new_cnpj != current.cnpj and await self.companies.exists_by_cnpj(new_cnpj):
            raise ex.Conflict("Já existe uma empresa com esse CNPJ.")
        current.name, current.cnpj = new_name, new_cnpj
        if niche is not None:
            current.niche = rules.niche(niche)
        if description is not None:
            current.description = rules.company_description(description)
        if website is not None:
            current.website = rules.website(website)
        if location is not None:
            current.location = rules.location(location)
        if instagram is not None:
            current.instagram = rules.instagram(instagram)
        saved = await self.companies.save(current)
        log.info("Empresa %s atualizada por %s", saved.id, actor.email)
        return saved

    async def delete(self, actor: User, id_: int) -> None:
        """Só a dona (ou um admin do sistema). Apaga também as vagas, as candidaturas, os membros e os convites."""
        await self.get(id_)
        member = await self.access.membership(actor, id_)
        if not actor.is_admin and not (member and member.owner):
            log.warning("%s tentou excluir a empresa %s sem ser a dona", actor.email, id_)
            raise ex.Forbidden("Só a dona da empresa pode excluí-la.")
        vacancy_ids = [v.id for v in await self.vacancies.find_by_company(id_)]
        await self.companies.delete_by_id(id_)
        if self.indexing is not None:
            for vacancy_id in vacancy_ids:
                self.indexing.remove(vacancy_id)
        log.info("Empresa %s excluída por %s (%d vaga(s) junto)", id_, actor.email, len(vacancy_ids))

    # ---- logo ----
    async def upload_photo(self, actor: User, id_: int, content: bytes | None) -> None:
        data, content_type = validate_photo(content)
        await self.get(id_)
        await self.access.require(actor, id_, P.COMPANY, "Você não pode editar os dados dessa empresa.")
        await self.photos.save(id_, data, content_type)

    async def remove_photo(self, actor: User, id_: int) -> None:
        await self.get(id_)
        await self.access.require(actor, id_, P.COMPANY, "Você não pode editar os dados dessa empresa.")
        await self.photos.delete(id_)

    async def photo(self, id_: int):
        photo = await self.photos.find(id_)
        if photo is None:
            raise ex.NotFound("Essa empresa não tem foto.")
        return photo

    # ---- membros ----
    async def list_members(self, actor: User, id_: int) -> list[MemberView]:
        await self.get(id_)
        await self._require_member(actor, id_)
        return [MemberView(m, u, ALL_PERMISSIONS if m.owner else perms.split(m.permissions))
                for m, u in await self.members.find_by_company_with_users(id_)]

    async def set_permissions(self, actor: User, id_: int, user_public_id, raw_permissions) -> CompanyMember:
        await self.get(id_)
        wanted = perms.parse_all(raw_permissions)
        await self._require_manage_members(actor, id_)
        target = await self._member_by_public_id(id_, user_public_id)
        if target.owner:
            raise ex.Forbidden("As permissões da dona da empresa não podem ser alteradas.")
        if target.user_id == actor.id:
            raise ex.Forbidden("Você não pode alterar as suas próprias permissões.")
        await self._require_can_grant(actor, id_, wanted - perms.split(target.permissions))
        await self.members.set_permissions(id_, target.user_id, wanted)
        log.info("%s mudou as permissões do usuário %s na empresa %s", actor.email, target.user_id, id_)
        return await self.members.find(id_, target.user_id)

    async def remove_member(self, actor: User, id_: int, user_public_id) -> None:
        """Quem tem `members` remove os outros; qualquer membro pode sair. A dona não pode ser removida."""
        await self.get(id_)
        target = await self._member_by_public_id(id_, user_public_id)
        if target.owner:
            raise ex.Forbidden("A dona da empresa não pode ser removida. Exclua a empresa, se for o caso.")
        if target.user_id != actor.id:
            await self._require_manage_members(actor, id_)
        await self.members.remove(id_, target.user_id)
        log.info("Membro %s saiu ou foi removido da empresa %s", target.user_id, id_)

    # ---- convites ----
    async def invite(self, actor: User, id_: int, raw_email, raw_permissions) -> CompanyInvitation:
        company = await self.get(id_)
        await self._require_manage_members(actor, id_)
        email = rules.email(raw_email)
        wanted = perms.parse_all(raw_permissions)
        await self._require_can_grant(actor, id_, wanted)
        invited = await self.users.find_by_email(email)
        if invited is not None and await self.members.find(id_, invited.id) is not None:
            raise ex.Conflict("Essa pessoa já faz parte da empresa.")
        invitation = await self.invitations.create(id_, email, wanted, actor.id)
        log.info("%s convidou %s para a empresa %s", actor.email, email, id_)
        if invited is not None:
            await self.notifier.user(invited.id, "Convite para uma empresa",
                                     f"{actor.name} convidou você para fazer parte de {company.name}.", "/empresas")
        return invitation

    async def company_invitations(self, actor: User, id_: int) -> list[InvitationView]:
        company = await self.get(id_)
        await self._require_manage_members(actor, id_)
        return [InvitationView(i, company.name, perms.split(i.permissions))
                for i in await self.invitations.find_by_company(id_)]

    async def cancel_invitation(self, actor: User, id_: int, invitation_id: int) -> None:
        await self.get(id_)
        await self._require_manage_members(actor, id_)
        invitation = await self.invitations.find_by_id(invitation_id)
        if invitation is None or invitation.company_id != id_:
            raise ex.NotFound("Convite não encontrado.")
        await self.invitations.delete(invitation_id)

    async def my_invitations(self, actor: User) -> list[InvitationView]:
        return [InvitationView(i, name, perms.split(i.permissions))
                for i, name in await self.invitations.find_by_email_with_company(actor.email)]

    async def accept(self, actor: User, invitation_id: int) -> Company:
        invitation = await self._my_invitation(actor, invitation_id)
        if await self.members.find(invitation.company_id, actor.id) is None:
            await self.members.add(invitation.company_id, actor.id, False, invitation.permissions)
        await self.invitations.delete(invitation_id)
        company = await self.get(invitation.company_id)
        log.info("%s aceitou o convite da empresa %s", actor.email, company.id)
        if invitation.invited_by is not None:
            await self.notifier.user(invitation.invited_by, "Convite aceito",
                                     f"{actor.name} entrou em {company.name}.", f"/empresas/{company.id}")
        return company

    async def decline(self, actor: User, invitation_id: int) -> None:
        await self._my_invitation(actor, invitation_id)
        await self.invitations.delete(invitation_id)
        log.info("%s recusou o convite %s", actor.email, invitation_id)

    # ---- internos ----
    async def _my_invitation(self, actor: User, invitation_id: int) -> CompanyInvitation:
        invitation = await self.invitations.find_by_id(invitation_id)
        if invitation is None or invitation.email != actor.email:
            raise ex.NotFound("Convite não encontrado.")  # o convite de outra pessoa nem aparece
        return invitation

    async def _member_by_public_id(self, company_id: int, public_id) -> CompanyMember:
        for m, user in await self.members.find_by_company_with_users(company_id):
            if user.public_id == public_id:
                return m
        raise ex.NotFound("Essa pessoa não é membro da empresa.")

    async def _require_member(self, actor: User, company_id: int) -> None:
        """A equipe é só da dona e de quem foi contratado: nem o admin do sistema vê se não fizer parte."""
        if await self.access.membership(actor, company_id) is None:
            log.warning("%s tentou acessar a equipe da empresa %s sem fazer parte", actor.email, company_id)
            raise ex.Forbidden("Só os membros veem a equipe da empresa.")

    async def _require_manage_members(self, actor: User, company_id: int) -> None:
        await self._require_member(actor, company_id)
        await self.access.require(actor, company_id, P.MEMBERS, "Você não pode gerenciar a equipe dessa empresa.")

    async def _require_can_grant(self, actor: User, company_id: int, wanted) -> None:
        """Ninguém concede o que não tem: quem gerencia a equipe não vira dono por tabela."""
        mine = await self.access.permissions(actor, company_id)
        extra = set(wanted) - set(mine)
        if extra:
            names = ", ".join(sorted(p.value for p in extra))
            raise ex.Forbidden(f"Você não pode conceder permissões que não tem: {names}.")
