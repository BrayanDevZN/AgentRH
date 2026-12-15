"""A conta do próprio usuário: ver, completar o perfil, ligar o 2FA e excluir. Foto de perfil e administração."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

import exceptions as ex
from logs import log as _log
from repository.database.models import Role, User, UserPhoto

from . import rules
from .photo import validate_photo

log = _log.getChild("service.user")


@dataclass(frozen=True)
class Update:
    """Campos nulos ficam como estão. cpf só pode ser preenchido uma vez (contas Google nascem sem ele)."""

    age: int | None = None
    gender: str | None = None
    two_factor: bool | None = None
    cpf: str | None = None
    name: str | None = None


class UserService:
    def __init__(self, user_aside, hasher, cache, policy):
        self.users, self.hasher, self.cache, self.policy = user_aside, hasher, cache, policy

    async def me(self, public_id: uuid.UUID) -> User:
        user = await self.users.find_by_public_id(public_id)
        if user is None:
            log.warning("Sessão de usuário que não existe mais: %s", public_id)
            raise ex.Unauthorized("Sessão inválida.")
        return user

    async def identity(self, public_id: uuid.UUID) -> User:
        """Leitura rápida de quem está logado (sem credenciais, possivelmente do cache). Não serve para alterar."""
        user = await self.users.find_identity_by_public_id(public_id)
        if user is None:
            raise ex.Unauthorized("Sessão inválida.")
        return user

    async def update(self, public_id: uuid.UUID, change: Update) -> User:
        user = await self.me(public_id)
        if change.age is not None:
            user.age = rules.age(change.age)
        if change.gender is not None:
            user.gender = rules.gender(change.gender)
        if change.cpf is not None:
            if user.cpf is not None:
                raise ex.Unprocessable("O CPF não pode ser alterado.")
            cpf = rules.cpf(change.cpf)
            if await self.users.exists_by_cpf(cpf):
                raise ex.Conflict("Esse CPF já está cadastrado.")
            user.cpf = cpf
        if change.two_factor is not None:
            if user.is_google and change.two_factor:
                raise ex.Unprocessable("Contas do Google não usam verificação em duas etapas.")
            user.two_factor = change.two_factor
        if change.name is not None:
            user.name = rules.name(change.name)
        saved = await self.users.save(user)
        log.info("Perfil atualizado: %s", saved.email)
        return saved

    async def complete_profile(self, public_id: uuid.UUID, cpf, age, gender) -> User:
        """Completa o cadastro de quem entrou com o Google: CPF, idade e gênero juntos e obrigatórios."""
        if not cpf or not str(cpf).strip() or age is None or not gender or not str(gender).strip():
            raise ex.Invalid("Informe CPF, idade e gênero.")
        user = await self.me(public_id)
        if user.cpf is not None and user.cpf != rules.cpf(cpf):
            raise ex.Unprocessable("O CPF não pode ser alterado.")
        return await self.update(public_id, Update(age, gender, None, cpf if user.cpf is None else None))

    async def delete_own(self, public_id: uuid.UUID, password: str | None) -> None:
        """Conta local confirma com a senha; conta do Google não tem senha e confirma pela própria sessão."""
        user = await self.me(public_id)
        self.policy.check_delete(user, user)
        if user.is_google:
            ok = True
        else:
            ok = user.password is not None and await self.hasher.matches(password, user.password)
        if not ok:
            log.warning("Exclusão de conta com senha incorreta: %s", user.email)
            raise ex.Unauthorized("Senha incorreta.")
        await self.users.delete_by_public_id(public_id)
        await self.cache.revoke_refresh_token(public_id)
        log.info("Conta excluída: %s", user.email)


class ProfilePhotoService:
    """Foto de perfil: o dono troca e remove; o dono e os admins veem."""

    def __init__(self, user_photo_aside, user_aside):
        self.photos, self.users = user_photo_aside, user_aside

    async def upload(self, actor: User, content: bytes | None) -> None:
        data, content_type = validate_photo(content)
        await self.photos.save(actor.id, data, content_type)

    async def remove(self, actor: User) -> None:
        await self.photos.delete(actor.id)

    async def has(self, user: User) -> bool:
        return await self.photos.exists(user.id)

    async def get(self, actor: User, target_public_id: uuid.UUID | None) -> UserPhoto:
        """target_public_id nulo significa a própria foto. Ver a de outro usuário é só para admin."""
        if target_public_id is None or target_public_id == actor.public_id:
            photo = await self.photos.find(actor.id)
        else:
            if not actor.is_admin:
                log.warning("%s tentou ver a foto de outro usuário", actor.email)
                raise ex.Forbidden("Você não pode ver a foto de outro usuário.")
            target = await self.users.find_by_public_id(target_public_id)
            if target is None:
                raise ex.NotFound("Usuário não encontrado.")
            photo = await self.photos.find(target.id)
        if photo is None:
            raise ex.NotFound("Sem foto de perfil.")
        return photo


class AdminService:
    """Administração de usuários, seguindo a tabela de permissões (admin e admin raiz)."""

    def __init__(self, user_aside, cache, policy):
        self.users, self.cache, self.policy = user_aside, cache, policy

    async def list_users(self, actor: User) -> list[User]:
        self.policy.require_admin(actor)
        return await self.users.find_all()

    async def get_user(self, actor: User, public_id: uuid.UUID) -> User:
        self.policy.require_admin(actor)
        return await self._find(public_id)

    async def set_role(self, actor: User, public_id: uuid.UUID, raw_role: str | None) -> User:
        """Admin promove candidato; só o admin raiz rebaixa."""
        self.policy.require_admin(actor)
        try:
            role = Role((raw_role or "").strip().lower())
        except ValueError:
            raise ex.Invalid("Papel inválido: use user ou admin.") from None
        target = await self._find(public_id)
        if target.role == role:
            return target
        if role == Role.ADMIN:
            self.policy.check_promote(actor, target)
        else:
            self.policy.check_demote(actor, target)
        target.role = role
        saved = await self.users.save(target)
        log.info("%s mudou o papel de %s para %s", actor.email, saved.email, role.value)
        return saved

    async def delete_user(self, actor: User, public_id: uuid.UUID) -> None:
        """Só o admin raiz exclui contas de terceiros; a conta do raiz não é excluída."""
        target = await self._find(public_id)
        self.policy.check_delete(actor, target)
        await self.users.delete_by_public_id(public_id)
        await self.cache.revoke_refresh_token(public_id)
        log.info("%s excluiu a conta de %s", actor.email, target.email)

    async def _find(self, public_id: uuid.UUID) -> User:
        user = await self.users.find_by_public_id(public_id)
        if user is None:
            raise ex.NotFound("Usuário não encontrado.")
        return user
