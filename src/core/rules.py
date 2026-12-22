"""Reglas de negocio puras: parseo sin excepciones, validaciones, closures SLA y match/case.

Este módulo no realiza I/O, no consulta reloj global ni usa bloques ``try/except``.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Callable

from src.core.models import (
    AlertaRetraso,
    EnvioCrudo,
    EnvioNormalizado,
    ErrorDominio,
    EstadoEnvio,
    PoliticaSLA,
    Severidad,
)
from src.core.monads import NOTHING, Err, Ok, Option, Result, Some, option_from_nullable

# Tablas inmutables de referencia (sin mutación posible).
TASAS_CAMBIO_A_USD: MappingProxyType[str, float] = MappingProxyType(
    {
        "USD": 1.0,
        "EUR": 1.08,
        "GBP": 1.27,
        "COP": 0.00024,
        "MXN": 0.058,
    }
)

SLA_POR_DEFECTO = PoliticaSLA(nombre="SLA_GENERAL", tolerancia_horas=2.0)

_ISO_UTC_PATTERN = re.compile(
    r"^(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})"
    r"T(?P<hour>\d{2}):(?P<minute>\d{2}):(?P<second>\d{2})Z$"
)


def _es_anio_bisiesto(anio: int) -> bool:
    return (anio % 4 == 0 and anio % 100 != 0) or (anio % 400 == 0)


def _dias_en_mes(anio: int, mes: int) -> int:
    match mes:
        case 1 | 3 | 5 | 7 | 8 | 10 | 12:
            return 31
        case 4 | 6 | 9 | 11:
            return 30
        case 2:
            return 29 if _es_anio_bisiesto(anio) else 28
        case _:
            return 0


def parsear_fecha_utc(
    texto: str,
    tracking_id: str,
    campo: str,
) -> Result[datetime, ErrorDominio]:
    """Parsea una fecha ISO-8601 UTC (``YYYY-MM-DDTHH:MM:SSZ``) de forma pura y sin excepciones."""
    coincidencia = _ISO_UTC_PATTERN.match(texto.strip())
    if coincidencia is None:
        return Err(
            ErrorDominio(
                codigo="ERR_PARSE_FECHA",
                detalle=f"Formato ISO-8601 UTC inválido: '{texto}'",
                tracking_id=tracking_id,
                campo=campo,
            )
        )

    anio = int(coincidencia.group("year"))
    mes = int(coincidencia.group("month"))
    dia = int(coincidencia.group("day"))
    hora = int(coincidencia.group("hour"))
    minuto = int(coincidencia.group("minute"))
    segundo = int(coincidencia.group("second"))

    max_dia = _dias_en_mes(anio, mes)
    fecha_valida = (
        1 <= anio <= 9999
        and 1 <= mes <= 12
        and 1 <= dia <= max_dia
        and 0 <= hora <= 23
        and 0 <= minuto <= 59
        and 0 <= segundo <= 59
    )
    if not fecha_valida:
        return Err(
            ErrorDominio(
                codigo="ERR_PARSE_FECHA",
                detalle=f"Fecha u hora fuera de rango calendario: '{texto}'",
                tracking_id=tracking_id,
                campo=campo,
            )
        )

    return Ok(datetime(anio, mes, dia, hora, minuto, segundo, tzinfo=timezone.utc))


def clasificar_estado_envio(
    estado_raw: str,
    tracking_id: str,
) -> Result[EstadoEnvio, ErrorDominio]:
    """Mapea el estado textual al enum ``EstadoEnvio`` usando pattern matching estructural."""
    match estado_raw.strip().lower():
        case "en_transito":
            return Ok(EstadoEnvio.EN_TRANSITO)
        case "entregado":
            return Ok(EstadoEnvio.ENTREGADO)
        case "aduana":
            return Ok(EstadoEnvio.ADUANA)
        case "cancelado":
            return Ok(EstadoEnvio.CANCELADO)
        case otro:
            return Err(
                ErrorDominio(
                    codigo="ERR_ESTADO_INVALIDO",
                    detalle=f"Estado de envío no reconocido: '{otro}'",
                    tracking_id=tracking_id,
                    campo="estado",
                )
            )


def clasificar_severidad(retraso_horas: float) -> Option[Severidad]:
    """Clasifica la severidad de un retraso en horas mediante pattern matching estructural."""
    match retraso_horas:
        case h if h <= 0.0:
            return NOTHING
        case h if h < 6.0:
            return Some(Severidad.MEDIA)
        case h if h < 24.0:
            return Some(Severidad.ALTA)
        case _:
            return Some(Severidad.CRITICA)


def validar_peso(peso_kg: float, tracking_id: str) -> Result[float, ErrorDominio]:
    """Valida que el peso sea estrictamente positivo."""
    if peso_kg <= 0:
        return Err(
            ErrorDominio(
                codigo="ERR_DOM_PESO",
                detalle=f"peso_kg debe ser > 0, recibido: {peso_kg}",
                tracking_id=tracking_id,
                campo="peso_kg",
            )
        )
    return Ok(peso_kg)


def validar_monto(monto: float, tracking_id: str) -> Result[float, ErrorDominio]:
    """Valida que el monto no sea negativo."""
    if monto < 0:
        return Err(
            ErrorDominio(
                codigo="ERR_DOM_MONTO",
                detalle=f"monto debe ser >= 0, recibido: {monto}",
                tracking_id=tracking_id,
                campo="monto",
            )
        )
    return Ok(monto)


def normalizar_monto_usd(
    monto: float,
    moneda: str,
    tracking_id: str,
) -> Result[float, ErrorDominio]:
    """Normaliza el monto a USD según la tabla inmutable de tasas de cambio."""
    codigo_moneda = moneda.strip().upper()
    tasa = TASAS_CAMBIO_A_USD.get(codigo_moneda)
    if tasa is None:
        return Err(
            ErrorDominio(
                codigo="ERR_DOM_MONEDA",
                detalle=f"Moneda no soportada: '{moneda}'",
                tracking_id=tracking_id,
                campo="moneda",
            )
        )
    return Ok(round(monto * tasa, 2))


def calcular_retraso(
    eta_utc: datetime,
    actual_utc: Option[datetime],
) -> Option[float]:
    """Calcula el desfase en horas cuando existe ``actual_utc``; en caso contrario retorna ``Nothing``."""
    return actual_utc.map(lambda actual: round((actual - eta_utc).total_seconds() / 3600.0, 2))


def parsear_envio(envio: EnvioCrudo) -> Result[EnvioNormalizado, ErrorDominio]:
    """Compone validaciones y normalizaciones usando encadenamiento monádico ``bind``."""
    tid = envio.tracking_id

    def _construir_actual(actual_raw: str | None) -> Result[Option[datetime], ErrorDominio]:
        return (
            option_from_nullable(actual_raw)
            .map(lambda txt: parsear_fecha_utc(txt, tid, "actual_utc").map(Some))
            .unwrap_or(Ok(NOTHING))
        )

    return clasificar_estado_envio(envio.estado, tid).bind(
        lambda estado: parsear_fecha_utc(envio.eta_utc, tid, "eta_utc").bind(
            lambda eta: _construir_actual(envio.actual_utc).bind(
                lambda actual_opt: validar_peso(envio.peso_kg, tid).bind(
                    lambda peso: validar_monto(envio.monto, tid).bind(
                        lambda monto: normalizar_monto_usd(monto, envio.moneda, tid).map(
                            lambda monto_usd: EnvioNormalizado(
                                tracking_id=tid,
                                fuente=envio.fuente,
                                sku=envio.sku,
                                estado=estado,
                                eta_utc=eta,
                                actual_utc=actual_opt,
                                peso_kg=peso,
                                monto_usd=monto_usd,
                                moneda_origen=envio.moneda.strip().upper(),
                                retraso_horas=calcular_retraso(eta, actual_opt),
                            )
                        )
                    )
                )
            )
        )
    )


def buscar_politica_sla(
    envio: EnvioNormalizado,
    politicas: tuple[PoliticaSLA, ...],
) -> Option[PoliticaSLA]:
    """Busca una política SLA específica por SKU o fuente; si no existe retorna ``Nothing``."""
    por_sku = tuple(p for p in politicas if p.sku is not None and p.sku == envio.sku)
    if por_sku:
        return Some(por_sku[0])

    por_fuente = tuple(p for p in politicas if p.fuente is not None and p.fuente == envio.fuente)
    if por_fuente:
        return Some(por_fuente[0])

    return NOTHING


def crear_evaluador_sla(
    tolerancia_horas: float,
    nombre_politica: str = "SLA_CONFIGURABLE",
) -> Callable[[EnvioNormalizado], Option[AlertaRetraso]]:
    """Closure configurable que genera un evaluador puro de alertas SLA por tolerancia de horas."""

    def evaluar(envio: EnvioNormalizado) -> Option[AlertaRetraso]:
        match envio.estado:
            case EstadoEnvio.CANCELADO:
                return NOTHING
            case _:
                return envio.retraso_horas.bind(
                    lambda retraso: NOTHING
                    if retraso <= tolerancia_horas
                    else clasificar_severidad(retraso).map(
                        lambda severidad: AlertaRetraso(
                            tracking_id=envio.tracking_id,
                            fuente=envio.fuente,
                            sku=envio.sku,
                            estado=envio.estado,
                            retraso_horas=retraso,
                            tolerancia_sla_horas=tolerancia_horas,
                            politica_aplicada=nombre_politica,
                            severidad=severidad,
                        )
                    )
                )

    return evaluar


def evaluar_sla_con_politicas(
    envio: EnvioNormalizado,
    politicas: tuple[PoliticaSLA, ...],
    politica_default: PoliticaSLA = SLA_POR_DEFECTO,
) -> Option[AlertaRetraso]:
    """Resuelve la política aplicable usando ``Option`` y delega al closure ``crear_evaluador_sla``."""
    politica = buscar_politica_sla(envio, politicas).unwrap_or(politica_default)
    evaluador = crear_evaluador_sla(
        tolerancia_horas=politica.tolerancia_horas,
        nombre_politica=politica.nombre,
    )
    return evaluador(envio)


def estado_permite_alerta(estado: EstadoEnvio) -> bool:
    """Indica mediante ``match/case`` si el estado del envío participa en la emisión de alertas."""
    match estado:
        case EstadoEnvio.CANCELADO:
            return False
        case EstadoEnvio.EN_TRANSITO | EstadoEnvio.ENTREGADO | EstadoEnvio.ADUANA:
            return True
