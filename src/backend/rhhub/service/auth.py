"""Cadastro, login (com 2FA opcional), refresh, logout, troca e recuperação de senha e login com Google."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from rhhub.domain import exceptions as ex
from rhhub.domain import rules
from rhhub.domain.auth import CodePurpose, JwtService, TokenType
from rhhub.domain.models import AuthProvider, Role, User

BAD_CREDENTIALS = "E-mail ou senha incorretos."
ALREADY_SET_UP = "O sistema já foi configurado: já existe um administrador."
NO_ACCOUNT = "Não encontramos uma conta com esse e-mail. Crie uma conta para entrar."


@dataclass(frozen=True)
class Session:
    user: User
    access_token: str
    refresh_token: str


@dataclass(frozen=True)
class LoginResult:
    """Ou a sessão aberta, ou o token temporário que leva ao passo do 2FA."""

    session: Session | None
    two_factor_token: str | None = None

    @property
    def two_factor_required(self) -> bool:
        return self.session is None


@dataclass(frozen=True)
class CodeSent:
    """code só vem preenchido em ENVIRONMENT=test, para os testes não dependerem de e-mail."""

    code: str | None = None


class AuthService:
    def __init__(self, users, hasher, jwt: JwtService, refresh_tokens, codes, composer, email_sender, google,
                 expose_code: bool = False, clock=lambda: datetime.now(timezone.utc), policy=None):
        self.users, self.hasher, self.jwt = users, hasher, jwt
        self.refresh_tokens, self.codes, self.composer = refresh_tokens, codes, composer
        self.email, self.google = email_sender, google
        self.expose_code, self.clock, self.policy = expose_code, clock, policy
        self._setup_lock = asyncio.Lock()

    # ---- cadastro ----
    async def request_signup_code(self, raw_name, raw_email) -> CodeSent:
        name, address = rules.name(raw_name), rules.email(raw_email)
        if await self.users.exists_by_email(address):
            raise ex.Conflict("Esse e-mail já está cadastrado.")
        return await self._send_code(CodePurpose.SIGNUP, address, name)

    async def setup_required(self) -> bool:
        """Primeiro acesso: enquanto não existe nenhum administrador, a tela de configuração está liberada."""
        return not await self.users.exists_admin()

    async def register_admin(self, raw_name, raw_email, raw_cpf, raw_age, raw_gender, raw_password, raw_code) -> Session:
        """Cria a conta e já a torna administradora (e raiz). Só funciona enquanto não existir nenhum administrador."""
        async with self._setup_lock:  # duas pessoas na mesma hora: só a primeira vira admin
            if not await self.setup_required():
                raise ex.Conflict(ALREADY_SET_UP)
            session = await self.register(raw_name, raw_email, raw_cpf, raw_age, raw_gender, raw_password, raw_code,
                                          role=Role.ADMIN)
            if self.policy is not None and not self.policy.root_email:
                self.policy.root_email = session.user.email
            return session

    async def register(self, raw_name, raw_email, raw_cpf, raw_age, raw_gender, raw_password, raw_code,
                       role: Role = Role.USER) -> Session:
        name, address, cpf = rules.name(raw_name), rules.email(raw_email), rules.cpf(raw_cpf)
        age, gender = rules.age(raw_age), rules.gender(raw_gender)
        password, code = rules.password(raw_password), rules.code(raw_code)
        if await self.users.exists_by_email(address):
            raise ex.Conflict("Esse e-mail já está cadastrado.")
        if await self.users.exists_by_cpf(cpf):
            raise ex.Conflict("Esse CPF já está cadastrado.")
        await self.codes.verify(CodePurpose.SIGNUP, address, code)
        hashed = await self.hasher.hash(password)
        user = await self.users.save(User(None, uuid.uuid4(), name, address, cpf, age, gender, hashed, False,
                                          role, AuthProvider.LOCAL, None))
        return await self._open_session(user)

    # ---- login ----
    async def login(self, raw_email, password) -> LoginResult:
        address = rules.email(raw_email)
        user = await self.users.find_by_email(address)
        if user is None:
            raise ex.NotFound(NO_ACCOUNT)
        if user.is_google or user.password_hash is None:
            raise ex.Unauthorized("Essa conta usa o login com Google.")
        if not await self.hasher.matches(password, user.password_hash):
            raise ex.Unauthorized(BAD_CREDENTIALS)
        if user.two_factor:
            return LoginResult(None, self.jwt.issue(user.public_id, TokenType.TWO_FACTOR, self.clock()))
        return LoginResult(await self._open_session(user))

    async def send_two_factor_code(self, two_factor_token) -> CodeSent:
        claims = self.jwt.verify(two_factor_token, TokenType.TWO_FACTOR, self.clock())
        user = await self._user_or_unauthorized(claims.subject)
        return await self._send_code(CodePurpose.TWO_FACTOR, user.email, user.name)

    async def verify_two_factor(self, two_factor_token, raw_code) -> Session:
        claims = self.jwt.verify(two_factor_token, TokenType.TWO_FACTOR, self.clock())
        code = rules.code(raw_code)
        user = await self._user_or_unauthorized(claims.subject)
        await self.codes.verify(CodePurpose.TWO_FACTOR, user.email, code)
        return await self._open_session(user)

    # ---- sessão ----
    async def refresh(self, refresh_token) -> str:
        """Gera um access token novo. O refresh token continua o mesmo, até expirar ou ser revogado."""
        claims = self.jwt.verify(refresh_token, TokenType.REFRESH, self.clock())
        if not await self.refresh_tokens.is_current(claims.subject, claims.id):
            raise ex.Unauthorized("Sessão encerrada. Entre de novo.")
        user = await self._user_or_unauthorized(claims.subject)
        return self.jwt.issue(user.public_id, TokenType.ACCESS, self.clock())

    async def logout(self, public_id: uuid.UUID) -> None:
        await self.refresh_tokens.revoke(public_id)

    # ---- senha ----
    async def change_password(self, public_id, current, raw_new_password) -> None:
        new_password = rules.password(raw_new_password)
        user = await self._user_or_unauthorized(public_id)
        if user.is_google or user.password_hash is None:
            raise ex.Unprocessable("Contas do Google não têm senha.")
        if not await self.hasher.matches(current, user.password_hash):
            raise ex.Unauthorized("Senha atual incorreta.")
        await self.users.save(user.with_password_hash(await self.hasher.hash(new_password)))
        await self.refresh_tokens.revoke(public_id)

    async def request_password_reset(self, raw_email) -> CodeSent:
        """Responde igual exista ou não a conta, para não revelar quem está cadastrado."""
        address = rules.email(raw_email)
        user = await self.users.find_by_email(address)
        if user is None or user.is_google:
            return CodeSent(None)
        return await self._send_code(CodePurpose.PASSWORD_RESET, address, user.name)

    async def reset_password(self, raw_email, raw_code, raw_new_password) -> None:
        address, code, new_password = rules.email(raw_email), rules.code(raw_code), rules.password(raw_new_password)
        await self.codes.verify(CodePurpose.PASSWORD_RESET, address, code)
        user = await self.users.find_by_email(address)
        if user is None:
            raise ex.Unauthorized("Código inválido ou expirado.")
        await self.users.save(user.with_password_hash(await self.hasher.hash(new_password)))
        await self.refresh_tokens.revoke(user.public_id)

    # ---- Google ----
    def google_enabled(self) -> bool:
        return self.google.enabled

    def google_authorization_url(self, state: str) -> str:
        return self.google.authorization_url(state)

    async def setup_with_google(self, code: str) -> Session:
        """Primeiro acesso pelo Google: a conta (nova, ou já existente com esse e-mail) vira a administradora e raiz.
        Só funciona enquanto não existir nenhum administrador; depois responde 409."""
        async with self._setup_lock:
            if not await self.setup_required():
                raise ex.Conflict(ALREADY_SET_UP)
            session = await self.login_with_google(code, True, role=Role.ADMIN)
            if self.policy is not None and not self.policy.root_email:
                self.policy.root_email = session.user.email
            return session

    async def login_with_google(self, code: str, create_if_missing: bool = True, role: Role = Role.USER) -> Session:
        """Entra com a conta que já existe (pelo Google ou pelo e-mail, vinculando as duas). Se não existir, cria só
        quando create_if_missing (o cadastro com Google); no login comum dá NotFound. Contas Google não têm 2FA."""
        profile = await self.google.fetch_profile(code)
        if not profile.email_verified:
            raise ex.Unauthorized("O Google não verificou esse e-mail.")
        try:
            address = rules.email(profile.email)
        except ex.Invalid:
            raise ex.Forbidden("Só contas @gmail.com podem entrar.") from None
        user = await self.users.find_by_google_sub(profile.sub)
        if user is None:
            existing = await self.users.find_by_email(address)
            if existing is not None:
                user = await self.users.save(existing.with_google_sub(profile.sub))
        if user is not None and role == Role.ADMIN and not user.is_admin:
            user = await self.users.save(user.with_role(Role.ADMIN))
        if user is None:
            if not create_if_missing:
                raise ex.NotFound(NO_ACCOUNT)
            name = address.split("@")[0] if not profile.name.strip() else rules.name(profile.name)
            user = await self.users.save(User(None, uuid.uuid4(), name, address, None, None, None, None, False,
                                              role, AuthProvider.GOOGLE, profile.sub))
        return await self._open_session(user)

    # ---- admin raiz ----
    async def ensure_root_admin(self, raw_email, raw_password) -> User:
        """Cria o admin raiz se não existir e garante o papel de admin se já existir. Idempotente."""
        address, password = rules.email(raw_email), rules.password(raw_password)
        existing = await self.users.find_by_email(address)
        if existing is not None:
            return existing if existing.is_admin else await self.users.save(existing.with_role(Role.ADMIN))
        hashed = await self.hasher.hash(password)
        return await self.users.save(User(None, uuid.uuid4(), "Administrador", address, None, None, None, hashed,
                                          False, Role.ADMIN, AuthProvider.LOCAL, None))

    # ---- internos ----
    async def _send_code(self, purpose: CodePurpose, address: str, name: str) -> CodeSent:
        code = await self.codes.issue(purpose, address)
        await self.email.send(self.composer.verification_code(purpose, address, name, code))
        return CodeSent(code if self.expose_code else None)

    async def _user_or_unauthorized(self, public_id) -> User:
        user = await self.users.find_by_public_id(public_id)
        if user is None:
            raise ex.Unauthorized("Sessão inválida.")
        return user

    async def _open_session(self, user: User) -> Session:
        now = self.clock()
        refresh_id = str(uuid.uuid4())
        refresh = self.jwt.issue(user.public_id, TokenType.REFRESH, now, refresh_id)
        access = self.jwt.issue(user.public_id, TokenType.ACCESS, now)
        await self.refresh_tokens.save(user.public_id, refresh_id)
        return Session(user, access, refresh)
