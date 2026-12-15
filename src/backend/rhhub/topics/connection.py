"""Propriedades de conexão com o Kafka, comuns a admin, produtor e consumidor.

KAFKA_URL vazia ou none: Kafka local (localhost:9092). KAFKA_API_KEY preenchida: SASL_PLAINTEXT/PLAIN.
"""

from __future__ import annotations

import re

import exceptions as ex
from config.settings import Kafka as KafkaSettings
from config.settings import Settings
from logs import log as _log

log = _log.getChild("topics.connection")

DEFAULT_PORT = 9092
LOCAL = f"localhost:{DEFAULT_PORT}"
SAFE = re.compile(r"^[A-Za-z0-9_-]+$")


def parse_bootstrap(raw: str | None) -> str:
    """Aceita host, host:porta, kafka://host:porta, PLAINTEXT://host:porta e lista separada por vírgula."""
    if raw is None or raw.strip() == "" or raw.strip().lower() in ("none", "null"):
        return LOCAL
    servers = []
    for part in raw.split(","):
        address = re.sub(r"/+$", "", re.sub(r"^[A-Za-z_+]+://", "", part.strip()))
        if not address:
            continue
        host, _, port_text = address.rpartition(":") if ":" in address else (address, "", "")
        port = DEFAULT_PORT
        if port_text:
            try:
                port = int(port_text)
            except ValueError:
                log.critical("KAFKA_URL com porta inválida: %s", part.strip())
                raise ex.ConfigurationError(f"KAFKA_URL com porta inválida: {part.strip()}") from None
        if not host.strip() or not 1 <= port <= 65535:
            log.critical("KAFKA_URL inválida: %s", part.strip())
            raise ex.ConfigurationError(f"KAFKA_URL inválida: {part.strip()}")
        servers.append(f"{host}:{port}")
    if not servers:
        log.critical("KAFKA_URL inválida: %s", raw)
        raise ex.ConfigurationError(f"KAFKA_URL inválida: {raw}")
    return ",".join(servers)


def connection_kwargs(settings: KafkaSettings | Settings) -> dict:
    """bootstrap_servers e, se houver chave, a autenticação SASL. Serve para AIOKafkaAdminClient, produtor e consumidor."""
    kafka = settings.kafka if isinstance(settings, Settings) else settings
    kwargs: dict = {"bootstrap_servers": parse_bootstrap(kafka.url)}
    if kafka.has_api_key:
        user = kafka.api_user.strip() or "rhhub"
        key = kafka.api_key.strip()
        if not SAFE.match(user) or not SAFE.match(key):
            log.critical("KAFKA_API_USER ou KAFKA_API_KEY com caracteres inválidos")
            raise ex.ConfigurationError("KAFKA_API_USER e KAFKA_API_KEY só podem ter letras, números, '_' e '-'")
        kwargs.update(security_protocol="SASL_PLAINTEXT", sasl_mechanism="PLAIN", sasl_plain_username=user,
                      sasl_plain_password=key)
    return kwargs
