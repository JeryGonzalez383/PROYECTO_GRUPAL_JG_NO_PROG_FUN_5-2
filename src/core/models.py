"""Contratos de datos inmutables del Agregador Logístico.

Todas las estructuras usan ``@dataclass(frozen=True, slots=True)`` y colecciones
inmutables (``tuple``) para garantizar ausencia total de mutación in-place.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from src.core.monads import Option


class EstadoEnvio(str, Enum):
    """Estados operativos válidos de un envío dentro del agregador logístico."""

    EN_TRANSITO = "en_transito"
    ENTREGADO = "entregado"
    ADUANA = "aduana"
    CANCELADO = "cancelado"


class Severidad(str, Enum):
    """Nivel de severidad asignado a una alerta de retraso."""

    MEDIA = "MEDIA"
    ALTA = "ALTA"
    CRITICA = "CRITICA"


@dataclass(frozen=True, slots=True)
class ErrorDominio:
    """Error explícito de parseo o de regla de negocio con trazabilidad para cuarentena."""

    codigo: str
    detalle: str
    tracking_id: str = "DESCONOCIDO"
    campo: str = "registro"


@dataclass(frozen=True, slots=True)
class EnvioCrudo:
    """Representación inmutable de un registro tal como llega desde la capa de ingesta."""

    tracking_id: str
    fuente: str
    sku: str
    estado: str
    eta_utc: str
    actual_utc: str | None
    peso_kg: float
    monto: float
    moneda: str


@dataclass(frozen=True, slots=True)
class EnvioNormalizado:
    """Envío validado y normalizado listo para evaluación SLA y agregación de métricas."""

    tracking_id: str
    fuente: str
    sku: str
    estado: EstadoEnvio
    eta_utc: datetime
    actual_utc: Option[datetime]
    peso_kg: float
    monto_usd: float
    moneda_origen: str
    retraso_horas: Option[float]


@dataclass(frozen=True, slots=True)
class PoliticaSLA:
    """Regla inmutable de acuerdo de nivel de servicio (SLA) con tolerancia en horas."""

    nombre: str
    tolerancia_horas: float
    sku: str | None = None
    fuente: str | None = None


@dataclass(frozen=True, slots=True)
class AlertaRetraso:
    """Alerta inmutable emitida cuando un envío supera la tolerancia de su política SLA."""

    tracking_id: str
    fuente: str
    sku: str
    estado: EstadoEnvio
    retraso_horas: float
    tolerancia_sla_horas: float
    politica_aplicada: str
    severidad: Severidad


@dataclass(frozen=True, slots=True)
class ReporteMetricas:
    """Resumen agregado e inmutable producido por el pipeline funcional."""

    total_recibidos: int
    total_validos: int
    total_cuarentena: int
    total_con_reporte_actual: int
    total_retrasados: int
    total_alertas: int
    monto_total_usd: float
    peso_total_kg: float
    retraso_promedio_horas: float
    alertas_por_severidad: tuple[tuple[str, int], ...]
    envios_por_estado: tuple[tuple[str, int], ...]


@dataclass(frozen=True, slots=True)
class ResultadoProcesamiento:
    """Salida completa y determinista del pipeline para consumo de la Imperative Shell."""

    envios_validos: tuple[EnvioNormalizado, ...]
    alertas: tuple[AlertaRetraso, ...]
    cuarentena: tuple[ErrorDominio, ...]
    metricas: ReporteMetricas
