"""Cookies de sessão: HttpOnly, no caminho e com a duração de cada tipo de token."""

from __future__ import annotations

from auth import TokenType

OAUTH_STATE = "X-oauth_state"
OAUTH_STATE_SECONDS = 600


class Cookies:
    def __init__(self, secure: bool, same_site: str):
        self.secure = secure
        self.same_site = same_site.lower()

    def _set(self, response, name, value, path, same_site, max_age):
        response.set_cookie(name, value, max_age=max_age, path=path, secure=self.secure, httponly=True,
                            samesite=same_site)

    @staticmethod
    def _path(type_: TokenType) -> str:
        return "/" if type_ == TokenType.ACCESS else "/api/auth"

    def set(self, response, type_: TokenType, token: str) -> None:
        self._set(response, type_.cookie, token, self._path(type_), self.same_site, int(type_.lifetime.total_seconds()))

    def set_landing(self, response, type_: TokenType, token: str) -> None:
        """Cookie aberto na volta do Google: o navegador descarta SameSite=Strict numa cadeia vinda de outro site."""
        self._set(response, type_.cookie, token, self._path(type_), "lax", int(type_.lifetime.total_seconds()))

    def expire(self, response, type_: TokenType) -> None:
        self._set(response, type_.cookie, "", self._path(type_), self.same_site, 0)

    def clear_session(self, response) -> None:
        for type_ in TokenType:
            self.expire(response, type_)

    def state(self, response, value: str, clear: bool = False) -> None:
        """O state do OAuth volta numa navegação vinda do Google, então é Lax, e só vale 10 minutos."""
        self._set(response, OAUTH_STATE, value, "/login/oauth2", "lax", 0 if clear else OAUTH_STATE_SECONDS)

    def open_session(self, response, session) -> None:
        self.set(response, TokenType.ACCESS, session.access_token)
        self.set(response, TokenType.REFRESH, session.refresh_token)

    def open_google_session(self, response, session) -> None:
        self.set_landing(response, TokenType.ACCESS, session.access_token)
        self.set_landing(response, TokenType.REFRESH, session.refresh_token)
