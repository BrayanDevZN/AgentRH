"""Cadastro, login (com 2FA opcional), refresh, logout, troca e recuperação de senha e login com Google."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

import exceptions as ex
from auth import CodePurpose, JwtService, TokenType
from logs import log as _log
from repository.database.models import AuthProvider, Role, User

from . import rules

log = _log.getChild("service.auth")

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
    def __init__(self, user_aside, hasher, jwt: JwtService, cache, composer, sender, google, expose_code: bool = False,
                 clock=lambda: datetime.now(timezone.utc), policy=None):
        """`user_aside`: AsideManager.user_aside. `cache`: CacheManager (códigos e refresh tokens). `sender`: e-mail."""
        self.users, self.hasher, self.jwt, self.cache = user_aside, hasher, jwt, cache
        self.composer, self.email, self.google = composer, sender, google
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
            log.info("Primeiro administrador criado: %s", session.user.email)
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
        await self.cache.verify_code(CodePurpose.SIGNUP, address, code)
        hashed = await self.hasher.hash(password)
        user = await self.users.save(User(public_id=uuid.uuid4(), name=name, email=address, cpf=cpf, age=age,
                                          gender=gender, password=hashed, two_factor=False, role=role,
                                          provider=AuthProvider.LOCAL))
        log.info("Conta criada: %s (%s)", user.email, role.value)
        return await self._open_session(user)

    # ---- login ----
    async def login(self, raw_email, password) -> LoginResult:
        address = rules.email(raw_email)
        user = await self.users.find_by_email(address)
        if user is None:
            log.warning("Login de e-mail sem conta: %s", address)
            raise ex.NotFound(NO_ACCOUNT)
        if user.is_google or user.password is None:
            raise ex.Unauthorized("Essa conta usa o login com Google.")
        if not await self.hasher.matches(password, user.password):
            log.warning("Senha incorreta para %s", address)
            raise ex.Unauthorized(BAD_CREDENTIALS)
        if user.two_factor:
            log.info("Login de %s pede o segundo fator", address)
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
        await self.cache.verify_code(CodePurpose.TWO_FACTOR, user.email, code)
        return await self._open_session(user)

    # ---- sessão ----
    async def refresh(self, refresh_token) -> str:
        """Gera um access token novo. O refresh token continua o mesmo, até expirar ou ser revogado."""
        claims = self.jwt.verify(refresh_token, TokenType.REFRESH, self.clock())
        if not await self.cache.is_current_refresh_token(claims.subject, claims.id):
            log.warning("Refresh token revogado ou substituído: %s", claims.subject)
            raise ex.Unauthorized("Sessão encerrada. Entre de novo.")
        user = await self._user_or_unauthorized(claims.subject)
        return self.jwt.issue(user.public_id, TokenType.ACCESS, self.clock())

    async def logout(self, public_id: uuid.UUID) -> None:
        await self.cache.revoke_refresh_token(public_id)

    # ---- senha ----
    async def change_password(self, public_id, current, raw_new_password) -> None:
        new_password = rules.password(raw_new_password)
        user = await self._user_or_unauthorized(public_id)
        if user.is_google or user.password is None:
            raise ex.Unprocessable("Contas do Google não têm senha.")
        if not await self.hasher.matches(current, user.password):
            log.warning("Troca de senha com senha atual incorreta: %s", user.email)
            raise ex.Unauthorized("Senha atual incorreta.")
        user.password = await self.hasher.hash(new_password)
        await self.users.save(user)
        await self.cache.revoke_refresh_token(public_id)
        log.info("Senha trocada: %s", user.email)

    async def request_password_reset(self, raw_email) -> CodeSent:
        """Responde igual exista ou não a conta, para não revelar quem está cadastrado."""
        address = rules.email(raw_email)
        user = await self.users.find_by_email(address)
        if user is None or user.is_google:
            log.info("Recuperação de senha pedida para e-mail sem conta local: %s", address)
            return CodeSent(None)
        return await self._send_code(CodePurpose.PASSWORD_RESET, address, user.name)

    async def reset_password(self, raw_email, raw_code, raw_new_password) -> None:
        address, code, new_password = rules.email(raw_email), rules.code(raw_code), rules.password(raw_new_password)
        await self.cache.verify_code(CodePurpose.PASSWORD_RESET, address, code)
        user = await self.users.find_by_email(address)
        if user is None:
            raise ex.Unauthorized("Código inválido ou expirado.")
        user.password = await self.hasher.hash(new_password)
        await self.users.save(user)
        await self.cache.revoke_refresh_token(user.public_id)
        log.info("Senha redefinida: %s", address)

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
            log.warning("Login do Google recusado (não é @gmail.com): %s", profile.email)
            raise ex.Forbidden("Só contas @gmail.com podem entrar.") from None
        user = await self.users.find_by_google_sub(profile.sub)
        if user is None:
            existing = await self.users.find_by_email(address)
            if existing is not None:
                existing.google_sub = profile.sub
                user = await self.users.save(existing)
        if user is not None and role == Role.ADMIN and not user.is_admin:
            user.role = Role.ADMIN
            user = await self.users.save(user)
        if user is None:
            if not create_if_missing:
                raise ex.NotFound(NO_ACCOUNT)
            name = address.split("@")[0] if not profile.name.strip() else rules.name(profile.name)
            user = await self.users.save(User(public_id=uuid.uuid4(), name=name, email=address, two_factor=False,
                                              role=role, provider=AuthProvider.GOOGLE, google_sub=profile.sub))
            log.info("Conta criada pelo Google: %s", address)
        return await self._open_session(user)

    # ---- admin raiz ----
    async def ensure_root_admin(self, raw_email, raw_password) -> User:
        """Cria o admin raiz se não existir e garante o papel de admin se já existir. Idempotente."""
        address, password = rules.email(raw_email), rules.password(raw_password)
        existing = await self.users.find_by_email(address)
        if existing is not None:
            if existing.is_admin:
                return existing
            existing.role = Role.ADMIN
            return await self.users.save(existing)
        hashed = await self.hasher.hash(password)
        user = await self.users.save(User(public_id=uuid.uuid4(), name="Administrador", email=address, password=hashed,
                                          two_factor=False, role=Role.ADMIN, provider=AuthProvider.LOCAL))
        log.info("Administrador raiz criado: %s", address)
        return user

    # ---- internos ----
    async def _send_code(self, purpose: CodePurpose, address: str, name: str) -> CodeSent:
        code = await self.cache.issue_code(purpose, address)
        await self.email.send(self.composer.verification_code(purpose, address, name, code))
        return CodeSent(code if self.expose_code else None)

    async def _user_or_unauthorized(self, public_id) -> User:
        user = await self.users.find_by_public_id(public_id)
        if user is None:
            log.warning("Sessão de usuário que não existe mais: %s", public_id)
            raise ex.Unauthorized("Sessão inválida.")
        return user

    async def _open_session(self, user: User) -> Session:
        now = self.clock()
        refresh_id = str(uuid.uuid4())
        refresh = self.jwt.issue(user.public_id, TokenType.REFRESH, now, refresh_id)
        access = self.jwt.issue(user.public_id, TokenType.ACCESS, now)
        await self.cache.save_refresh_token(user.public_id, refresh_id)
        log.info("Sessão aberta: %s", user.email)
        return Session(user, access, refresh)
