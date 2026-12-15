"""Configuração global de logs.

Importe o objeto já instanciado em qualquer camada:

    from logs import log
    log.info("algo aconteceu")

Grava no console (colorido) e em arquivo (texto puro, com rotação). Variáveis de ambiente:
LOG_LEVEL (padrão INFO), LOG_DIR (padrão ./logs) e LOG_FILE (padrão rhhub.log).
"""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
LOG_DIR = Path(os.environ.get("LOG_DIR", Path(__file__).resolve().parent / "logs"))
LOG_FILE = os.environ.get("LOG_FILE", "rhhub.log")
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
MAX_BYTES = 5 * 1024 * 1024
BACKUPS = 5

RESET = "\033[0m"
DIM = "\033[2m"
BOLD = "\033[1m"
LEVEL_COLORS = {
    logging.DEBUG: "\033[36m",       # ciano
    logging.INFO: "\033[32m",        # verde
    logging.WARNING: "\033[33m",     # amarelo
    logging.ERROR: "\033[31m",       # vermelho
    logging.CRITICAL: "\033[1;97;41m",  # branco sobre vermelho
}


class ColorFormatter(logging.Formatter):
    """Formato do console: hora esmaecida, nível colorido, origem em negrito."""

    def format(self, record: logging.LogRecord) -> str:
        color = LEVEL_COLORS.get(record.levelno, "")
        when = self.formatTime(record, "%H:%M:%S")
        message = record.getMessage()
        line = (f"{DIM}{when}{RESET} {color}{record.levelname:<8}{RESET} "
                f"{BOLD}{record.name}{RESET} {DIM}=>{RESET} {message}")
        if record.exc_info:
            line += "\n" + color + self.formatException(record.exc_info) + RESET
        return line


def _use_color() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return sys.stderr.isatty()


def _configure() -> logging.Logger:
    logger = logging.getLogger("rhhub")
    if logger.handlers:  # já configurado (import repetido ou reload)
        return logger

    logger.setLevel(LOG_LEVEL)
    logger.propagate = False
    formatter = logging.Formatter(LOG_FORMAT)

    console = logging.StreamHandler()
    console.setFormatter(ColorFormatter() if _use_color() else formatter)
    logger.addHandler(console)

    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        file = RotatingFileHandler(LOG_DIR / LOG_FILE, maxBytes=MAX_BYTES,
                                   backupCount=BACKUPS, encoding="utf-8")
        file.setFormatter(formatter)
        logger.addHandler(file)
    except OSError as exc:  # sem permissão de escrita: segue só no console
        logger.warning("Logs em arquivo desativados (%s): %s", LOG_DIR, exc)

    logging.getLogger("aiokafka").setLevel(logging.WARNING)
    return logger


log = _configure()
