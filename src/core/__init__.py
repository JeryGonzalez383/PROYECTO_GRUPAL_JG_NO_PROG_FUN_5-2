"""Functional Core: exclusivamente datos inmutables y funciones puras deterministas."""

from src.core.models import (
    AlertaRetraso,
    EnvioCrudo,
    EnvioNormalizado,
    ErrorDominio,
    EstadoEnvio,
    PoliticaSLA,
    ReporteMetricas,
    ResultadoProcesamiento,
    Severidad,
)
from src.core.monads import Err, Nothing, Ok, Option, Result, Some, nothing

__all__ = [
    "AlertaRetraso",
    "EnvioCrudo",
    "EnvioNormalizado",
    "ErrorDominio",
    "EstadoEnvio",
    "PoliticaSLA",
    "ReporteMetricas",
    "ResultadoProcesamiento",
    "Severidad",
    "Option",
    "Some",
    "Nothing",
    "nothing",
    "Result",
    "Ok",
    "Err",
]
