"""OAuth2 do Google (fluxo de código): monta a URL, troca o code pelo token e lê o perfil no userinfo."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from rhhub.domain import exceptions as ex
from rhhub.infra.config.settings import Settings

log = logging.getLogger(__name__)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


@dataclass(frozen=True)
class GoogleProfile:
    sub: str
    email: str
    email_verified: bool
    name: str


class LoginFailure(Exception):
    """O Google (ou a rede até ele) recusou o login. reason não tem dado sensível: vai na URL de volta ao front."""

    def __init__(self, reason: str):
        super().__init__(f"Google recusou o login: {reason}")
        self.reason = reason


class DisabledGoogle:
    enabled = False

    def authorization_url(self, state: str) -> str:
        raise ex.NotFound("Login com Google desativado.")

    async def fetch_profile(self, code: str) -> GoogleProfile:
        raise ex.NotFound("Login com Google desativado.")


class GoogleOAuthClient:
    enabled = True

    def __init__(self, client_id: str, client_secret: str, redirect_uri: str, auth_url: str = AUTH_URL,
                 token_url: str = TOKEN_URL, userinfo_url: str = USERINFO_URL,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.client_id, self.client_secret, self.redirect_uri = client_id, client_secret, redirect_uri
        self.auth_url, self.token_url, self.userinfo_url = auth_url, token_url, userinfo_url
        self._client = httpx.AsyncClient(timeout=10, transport=transport)

    def authorization_url(self, state: str) -> str:
        return (f"{self.auth_url}?client_id={quote(self.client_id, safe='')}"
                f"&redirect_uri={quote(self.redirect_uri, safe='')}&response_type=code"
                f"&scope={quote('openid email profile', safe='')}&state={quote(state, safe='')}"
                "&prompt=select_account")

    async def fetch_profile(self, code: str) -> GoogleProfile:
        if not code or not code.strip():
            raise ex.Unauthorized("Login com Google sem código.")
        try:
            token = await self._client.post(self.token_url, data={
                "code": code, "client_id": self.client_id, "client_secret": self.client_secret,
                "redirect_uri": self.redirect_uri, "grant_type": "authorization_code"})
            token.raise_for_status()
            access = str(token.json().get("access_token", ""))
            if not access:
                raise ex.Unauthorized("O Google não confirmou o login.")
            info = await self._client.get(self.userinfo_url, headers={"Authorization": f"Bearer {access}"})
            info.raise_for_status()
            data = info.json()
        except ex.DomainException:
            raise
        except httpx.HTTPStatusError as e:
            log.warning("Google recusou (%s em %s): %s", e.response.status_code, e.request.url.host, e.response.text)
            raise LoginFailure(self._reason(e)) from e
        except (httpx.HTTPError, ValueError) as e:
            log.warning("Falha ao falar com o Google: %r", e)
            raise LoginFailure("google_unreachable") from e
        profile = GoogleProfile(str(data.get("sub", "")), str(data.get("email", "")).lower(),
                                bool(data.get("email_verified", False)), str(data.get("name", "")))
        if not profile.sub or not profile.email:
            raise ex.Unauthorized("O Google não confirmou o login.")
        return profile

    @staticmethod
    def _reason(error: httpx.HTTPStatusError) -> str:
        """O campo "error" da resposta do Google (invalid_client, invalid_grant...); sem ele, o status HTTP."""
        try:
            code = str(error.response.json().get("error", ""))
            if re.fullmatch(r"[a-z_]{3,40}", code):
                return code
        except ValueError:
            pass
        return f"google_http_{error.response.status_code}"

    async def close(self) -> None:
        await self._client.aclose()


def build_google(settings: Settings):
    g = settings.google
    if not g.enabled:
        return DisabledGoogle()
    missing = [name for name, value in (("GOOGLE_CLIENT_ID", g.client_id), ("GOOGLE_CLIENT_SECRET", g.client_secret),
                                        ("GOOGLE_REDIRECT_URI", g.redirect_uri)) if not value.strip()]
    if missing:
        raise RuntimeError("GOOGLE_OAUTH_ENABLED=true exige: " + ", ".join(missing))
    return GoogleOAuthClient(g.client_id.strip(), g.client_secret.strip(), g.redirect_uri.strip())
