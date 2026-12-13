"""Contratos HTTP y de respuesta final del agente."""

from collections import Counter
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .config import settings
from .model import model
from .filters import FilterClaim
from .concept_map import Variant


class QueryState(BaseModel):
    model_config = ConfigDict(extra='forbid')
    version: Literal[1] = 1
    tema: str = Field(min_length=1, max_length=4000)
    idioma: Literal['es', 'en', 'pt'] = 'es'
    programas: list[int] = Field(default_factory=list, max_length=100)
    programas_excluidos: list[int] = Field(default_factory=list, max_length=100)
    filtros: list[FilterClaim] = Field(default_factory=list, max_length=100)
    catalog_digest: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')
    busqueda_id: str = Field(default_factory=lambda: 's_' + uuid4().hex, pattern=r'^s_[a-f0-9]{32}$')
    rondas_aclaracion: int = Field(default=0, ge=0, le=2)
    aclaracion_pendiente: bool = False
    preguntas_realizadas: list[str] = Field(default_factory=list, max_length=2)
    aspectos_preguntados: list[str] = Field(default_factory=list, max_length=2)
    temas_preguntados: list[str] = Field(default_factory=list, max_length=2)
    interpretaciones_pendientes: list[str] = Field(default_factory=list, max_length=3)
    aclaracion_cerrada: bool = False


class RagExample(BaseModel):
    """Ejemplos seleccionados exclusivamente por el Backend autenticado."""
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=64)
    revision_id: int = Field(gt=0)
    stage: Literal["clarification", "recommendation", "abstention"]
    scope: Literal["general", "catalog"]
    language: Literal["es", "en", "pt"]
    prompt: str = Field(min_length=1, max_length=8000)
    context: dict = Field(default_factory=dict)
    respuesta: dict
    notas: str = Field(min_length=1, max_length=12000)
    similarity: float = Field(ge=-1, le=1, allow_inf_nan=False)


class QueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=3, max_length=4000)
    previous_prompt: str = Field(default="", max_length=4000)
    previous_topic: str = Field(default="", max_length=4000)
    previous_state: QueryState | None = None
    rag_examples: list[RagExample] = Field(default_factory=list, max_length=9)
    catalog_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    return_analysis: bool = False
    model_name: str = Field(default_factory=lambda: model.name, min_length=1, max_length=120)

    @field_validator("rag_examples")
    @classmethod
    def limit_examples_per_stage(cls, examples: list[RagExample]) -> list[RagExample]:
        if any(count > 3 for count in Counter(example.stage for example in examples).values()):
            raise ValueError("Cada fase admite hasta tres ejemplos RAG.")
        return examples

    @field_validator("model_name")
    @classmethod
    def safe_model_name(cls, value: str) -> str:
        if not all(char.isalnum() or char in "._:/-" for char in value):
            raise ValueError("Nombre de modelo inválido.")
        if not model.accepts(value):
            raise ValueError("El modelo solicitado no está servido por esta réplica.")
        return value


class ProgramSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int
    nombre: str = Field(min_length=1)
    puntuacion: float = Field(ge=0, le=1)
    razon: str = Field(min_length=1)


class SearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plataforma_id: int | None
    plataforma: str = Field(min_length=1)
    cadena: str = Field(min_length=1)
    justificacion: str = Field(min_length=1)
    variante: Variant | None = None


class UnappliedFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plataforma_id: int | None
    plataforma: str = Field(min_length=1)
    filtro: str = Field(min_length=1)


class RecommendationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    estado: Literal["ok", "informacion_catalogo", "fuera_de_tema", "informacion_insuficiente", "error_sistema"]
    mensaje: str | None
    programas_seleccionados: list[ProgramSelection]
    busquedas: list[SearchResult]
    filtros_no_aplicados: list[UnappliedFilter]

    @model_validator(mode="after")
    def validate_message(self) -> "RecommendationResponse":
        counts = {}
        for search in self.busquedas:
            key = search.plataforma_id if search.plataforma_id is not None else search.plataforma
            counts[key] = counts.get(key, 0) + 1
            if counts[key] > (5 if key == "generica" else 3):
                raise ValueError("Se excedió el máximo de cadenas del buscador.")
        if self.estado in {"fuera_de_tema", "error_sistema"} and (
            self.programas_seleccionados or self.busquedas or self.filtros_no_aplicados
        ):
            raise ValueError("Un rechazo o error no puede incluir recomendaciones.")
        if self.estado == "ok" and any(search.plataforma_id is not None for search in self.busquedas):
            if not self.programas_seleccionados or self.mensaje is not None:
                raise ValueError("Una recomendación por plataforma requiere programas y mensaje nulo.")
        if self.estado == "ok" and not self.busquedas:
            raise ValueError("busquedas no puede estar vacío cuando estado es ok.")
        if self.estado != "ok" and not self.mensaje:
            raise ValueError("mensaje es obligatorio cuando estado no es ok.")
        return self
