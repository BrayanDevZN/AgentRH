"""Qdrant: conexão, buscas vetoriais (vagas e currículos) e o `VectorManager` que junta tudo."""

from .connect import QdrantConnection
from .manage import VectorManager
from .resume import ResumeVectorStore
from .vacancy import VacancyVectorStore

__all__ = ["QdrantConnection", "ResumeVectorStore", "VacancyVectorStore", "VectorManager"]
