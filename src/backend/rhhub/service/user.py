"""A conta do próprio usuário: ver, completar o perfil, ligar o 2FA e excluir. Foto de perfil e administração."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from rhhub.domain import exceptions as ex
from rhhub.domain import rules
from rhhub.domain.models import ProfilePhoto, Role, User


@dataclass(frozen=True)
class Update:
    """Campos nulos ficam como estão. cpf só pode ser preenchido uma vez (contas Google nascem sem ele)."""

    age: int | None = None
    gender: str | None = None
    two_factor: bool | None = None
    cpf: str | None = None
    name: str | None = None


class UserService:
    def __init__(self, users, hasher, refresh_tokens, policy):
        self.users, self.hasher, self.refresh_tokens, self.policy = users, hasher, refresh_tokens, policy

    async def me(self, public_id: uuid.UUID) -> User:
        user = await self.users.find_by_public_id(public_id)
        if user is None:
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
        age = user.age if change.age is None else rules.age(change.age)
        gender = user.gender if change.gender is None else rules.gender(change.gender)
        cpf = user.cpf
        if change.cpf is not None:
            if user.cpf is not None:
                raise ex.Unprocessable("O CPF não pode ser alterado.")
            cpf = rules.cpf(change.cpf)
            if await self.users.exists_by_cpf(cpf):
                raise ex.Conflict("Esse CPF já está cadastrado.")
        two_factor = user.two_factor
        if change.two_factor is not None:
            if user.is_google and change.two_factor:
                raise ex.Unprocessable("Contas do Google não usam verificação em duas etapas.")
            two_factor = change.two_factor
        name = user.name if change.name is None else rules.name(change.name)
        return await self.users.save(user.with_name(name).with_profile(cpf, age, gender).with_two_factor(two_factor))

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
            ok = user.password_hash is not None and await self.hasher.matches(password, user.password_hash)
        if not ok:
            raise ex.Unauthorized("Senha incorreta.")
        await self.users.delete_by_public_id(public_id)
        await self.refresh_tokens.revoke(public_id)


class ProfilePhotoService:
    """Foto de perfil: o dono troca e remove; o dono e os admins veem."""

    def __init__(self, photos, users):
        self.photos, self.users = photos, users

    async def upload(self, actor: User, content: bytes | None) -> None:
        await self.photos.save(actor.id, ProfilePhoto.of(content))

    async def remove(self, actor: User) -> None:
        await self.photos.delete(actor.id)

    async def has(self, user: User) -> bool:
        return await self.photos.exists(user.id)

    async def get(self, actor: User, target_public_id: uuid.UUID | None) -> ProfilePhoto:
        """target_public_id nulo significa a própria foto. Ver a de outro usuário é só para admin."""
        if target_public_id is None or target_public_id == actor.public_id:
            photo = await self.photos.find(actor.id)
        else:
            if not actor.is_admin:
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

    def __init__(self, users, refresh_tokens, policy):
        self.users, self.refresh_tokens, self.policy = users, refresh_tokens, policy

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
        return await self.users.save(target.with_role(role))

    async def delete_user(self, actor: User, public_id: uuid.UUID) -> None:
        """Só o admin raiz exclui contas de terceiros; a conta do raiz não é excluída."""
        target = await self._find(public_id)
        self.policy.check_delete(actor, target)
        await self.users.delete_by_public_id(public_id)
        await self.refresh_tokens.revoke(public_id)

    async def _find(self, public_id: uuid.UUID) -> User:
        user = await self.users.find_by_public_id(public_id)
        if user is None:
            raise ex.NotFound("Usuário não encontrado.")
        return user
