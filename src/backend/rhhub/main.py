"""Ponto de entrada da API: `uvicorn rhhub.main:app`."""

import logging
import os

from rhhub.application.web.app import create_app
from rhhub.infra.config.settings import Settings

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("aiokafka").setLevel(logging.WARNING)

app = create_app(Settings.from_env())
