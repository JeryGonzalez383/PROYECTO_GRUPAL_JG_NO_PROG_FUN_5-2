"""Pipeline puro de transformación de datos compuesto con HOFs (map, filter, reduce) y lambdas.

Flujo declarativo:
    ingesta (Iterable[EnvioCrudo])
        → validación/parseo (Result[EnvioNormalizado, ErrorDominio])
        → partición en válidos y cuarentena
        → evaluación SLA y alertas (Option[AlertaRetraso])
        → consolidación de métricas inmutables (ReporteMetricas)
"""

from __future__ import annotations

from functools import reduce
from typing import Iterable, Iterator

from src.core.models import (
    AlertaRetraso,
    EnvioCrudo,
    EnvioNormalizado,
    ErrorDominio,
    PoliticaSLA,
    ReporteMetricas,
    ResultadoProcesamiento,
)
from src.core.monads import Err, Ok, Result, Some
from src.core.rules import (
    SLA_POR_DEFECTO,
    estado_permite_alerta,
    evaluar_sla_con_politicas,
    parsear_envio,
)


def transformar_flujo_lazy(
    envios_crudos: Iterable[EnvioCrudo],
) -> Iterator[Result[EnvioNormalizado, ErrorDominio]]:
    """Transforma un flujo de envíos de forma lazy usando ``map`` sin materializar en memoria."""
    return map(parsear_envio, envios_crudos)


def _acumular_conteo(
    conteos: tuple[tuple[str, int], ...],
    clave: str,
) -> tuple[tuple[str, int], ...]:
    """Actualiza de forma inmutable una tupla de pares ``(clave, cantidad)``."""
    encontrado = any(k == clave for k, _ in conteos)
    if encontrado:
        return tuple((k, v + 1 if k == clave else v) for k, v in conteos)
    return conteos + ((clave, 1),)


def consolidar_metricas(
    total_recibidos: int,
    envios_validos: tuple[EnvioNormalizado, ...],
    cuarentena: tuple[ErrorDominio, ...],
    alertas: tuple[AlertaRetraso, ...],
) -> ReporteMetricas:
    """Agrega métricas del flujo usando ``filter``, ``map`` y ``reduce`` sin mutación."""
    retrasos_cerrados = tuple(
        envio.retraso_horas.value
        for envio in filter(lambda e: e.retraso_horas.is_some(), envios_validos)
        if isinstance(envio.retraso_horas, Some)
    )

    total_retrasados = len(tuple(filter(lambda r: r > 0.0, retrasos_cerrados)))

    monto_total_usd = round(
        reduce(lambda acc, e: acc + e.monto_usd, envios_validos, 0.0),
        2,
    )
    peso_total_kg = round(
        reduce(lambda acc, e: acc + e.peso_kg, envios_validos, 0.0),
        2,
    )
    retraso_promedio = (
        round(
            reduce(lambda acc, r: acc + r, retrasos_cerrados, 0.0) / len(retrasos_cerrados),
            2,
        )
        if retrasos_cerrados
        else 0.0
    )

    alertas_por_severidad = reduce(
        lambda acc, alerta: _acumular_conteo(acc, alerta.severidad.value),
        alertas,
        (),
    )
    envios_por_estado = reduce(
        lambda acc, envio: _acumular_conteo(acc, envio.estado.value),
        envios_validos,
        (),
    )

    return ReporteMetricas(
        total_recibidos=total_recibidos,
        total_validos=len(envios_validos),
        total_cuarentena=len(cuarentena),
        total_con_reporte_actual=len(retrasos_cerrados),
        total_retrasados=total_retrasados,
        total_alertas=len(alertas),
        monto_total_usd=monto_total_usd,
        peso_total_kg=peso_total_kg,
        retraso_promedio_horas=retraso_promedio,
        alertas_por_severidad=alertas_por_severidad,
        envios_por_estado=envios_por_estado,
    )


def ejecutar_pipeline(
    envios_crudos: Iterable[EnvioCrudo],
    politicas_sla: tuple[PoliticaSLA, ...] = (),
    politica_default: PoliticaSLA = SLA_POR_DEFECTO,
) -> ResultadoProcesamiento:
    """Ejecuta el pipeline puro completo sobre un flujo iterable de ``EnvioCrudo``."""

    def _particionar(
        estado: tuple[int, tuple[EnvioNormalizado, ...], tuple[ErrorDominio, ...]],
        resultado: Result[EnvioNormalizado, ErrorDominio],
    ) -> tuple[int, tuple[EnvioNormalizado, ...], tuple[ErrorDominio, ...]]:
        total, validos, errores = estado
        match resultado:
            case Ok(value=envio):
                return (total + 1, validos + (envio,), errores)
            case Err(error=err):
                return (total + 1, validos, errores + (err,))

    total_recibidos, envios_validos, cuarentena = reduce(
        _particionar,
        transformar_flujo_lazy(envios_crudos),
        (0, (), ()),
    )

    envios_elegibles = filter(lambda e: estado_permite_alerta(e.estado), envios_validos)
    opciones_alerta = map(
        lambda e: evaluar_sla_con_politicas(e, politicas_sla, politica_default),
        envios_elegibles,
    )
    alertas = tuple(
        opt.value for opt in filter(lambda opt: opt.is_some(), opciones_alerta)
        if isinstance(opt, Some)
    )

    metricas = consolidar_metricas(
        total_recibidos=total_recibidos,
        envios_validos=envios_validos,
        cuarentena=cuarentena,
        alertas=alertas,
    )

    return ResultadoProcesamiento(
        envios_validos=envios_validos,
        alertas=alertas,
        cuarentena=cuarentena,
        metricas=metricas,
    )
