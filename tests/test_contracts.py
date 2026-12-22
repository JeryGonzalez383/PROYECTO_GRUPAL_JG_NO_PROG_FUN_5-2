"""Pruebas iniciales de contratos inmutables, mónadas Option/Result y reglas con match/case."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.core.models import (
    AlertaRetraso,
    EnvioCrudo,
    EnvioNormalizado,
    ErrorDominio,
    EstadoEnvio,
    PoliticaSLA,
    ReporteMetricas,
    Severidad,
)
from src.core.monads import NOTHING, Err, Ok, Some
from src.core.pipeline import ejecutar_pipeline
from src.core.rules import (
    clasificar_estado_envio,
    clasificar_severidad,
    crear_evaluador_sla,
    parsear_envio,
    parsear_fecha_utc,
)
from src.shell.ingest_async import leer_json_lazy


def _envio_crudo_valido() -> EnvioCrudo:
    return EnvioCrudo(
        tracking_id="ENV-TEST-1",
        fuente="carrier_a_csv",
        sku="SKU-LAP-01",
        estado="en_transito",
        eta_utc="2026-12-20T12:00:00Z",
        actual_utc="2026-12-20T16:00:00Z",
        peso_kg=2.0,
        monto=500.0,
        moneda="USD",
    )


def test_inmutabilidad_contratos_dominio() -> None:
    """Verifica que todos los DTOs del Functional Core lancen FrozenInstanceError al mutar."""
    crudo = _envio_crudo_valido()
    with pytest.raises(FrozenInstanceError):
        crudo.peso_kg = 99.0  # type: ignore[misc]

    error = ErrorDominio(codigo="ERR_TEST", detalle="detalle")
    with pytest.raises(FrozenInstanceError):
        error.codigo = "OTRO"  # type: ignore[misc]

    politica = PoliticaSLA(nombre="SLA_TEST", tolerancia_horas=2.0)
    with pytest.raises(FrozenInstanceError):
        politica.tolerancia_horas = 5.0  # type: ignore[misc]

    alerta = AlertaRetraso(
        tracking_id="ENV-1",
        fuente="carrier_a_csv",
        sku="SKU-1",
        estado=EstadoEnvio.EN_TRANSITO,
        retraso_horas=4.0,
        tolerancia_sla_horas=2.0,
        politica_aplicada="SLA_TEST",
        severidad=Severidad.MEDIA,
    )
    with pytest.raises(FrozenInstanceError):
        alerta.severidad = Severidad.CRITICA  # type: ignore[misc]

    metricas = ReporteMetricas(
        total_recibidos=1,
        total_validos=1,
        total_cuarentena=0,
        total_con_reporte_actual=1,
        total_retrasados=1,
        total_alertas=1,
        monto_total_usd=500.0,
        peso_total_kg=2.0,
        retraso_promedio_horas=4.0,
        alertas_por_severidad=(("MEDIA", 1),),
        envios_por_estado=(("en_transito", 1),),
    )
    with pytest.raises(FrozenInstanceError):
        metricas.total_validos = 999  # type: ignore[misc]

    eta = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    normalizado = EnvioNormalizado(
        tracking_id="ENV-1",
        fuente="carrier_a_csv",
        sku="SKU-1",
        estado=EstadoEnvio.EN_TRANSITO,
        eta_utc=eta,
        actual_utc=Some(eta),
        peso_kg=2.0,
        monto_usd=500.0,
        moneda_origen="USD",
        retraso_horas=Some(0.0),
    )
    with pytest.raises(FrozenInstanceError):
        normalizado.monto_usd = 0.0  # type: ignore[misc]


def test_inmutabilidad_monadas() -> None:
    """Verifica que Option y Result sean inmutables."""
    opt = Some(10)
    ok = Ok(42)
    err = Err(ErrorDominio(codigo="E", detalle="d"))

    with pytest.raises(FrozenInstanceError):
        opt.value = 20  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        ok.value = 0  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        err.error = ErrorDominio(codigo="X", detalle="y")  # type: ignore[misc]


def test_encadenamiento_option() -> None:
    """Verifica map, bind, flat_map y unwrap_or en Some y Nothing."""
    resultado_some = (
        Some(5)
        .map(lambda x: x * 2)
        .bind(lambda x: Some(x + 3))
        .flat_map(lambda x: Some(f"valor={x}"))
        .unwrap_or("vacio")
    )
    assert resultado_some == "valor=13"

    resultado_nothing = (
        NOTHING.map(lambda x: x * 2)
        .bind(lambda x: Some(x + 3))
        .unwrap_or("por_defecto")
    )
    assert resultado_nothing == "por_defecto"


def test_encadenamiento_result() -> None:
    """Verifica cortocircuito en Err y propagación en Ok."""
    ok_chain = (
        Ok(10)
        .map(lambda x: x + 5)
        .bind(lambda x: Ok(x * 2))
        .unwrap_or(-1)
    )
    assert ok_chain == 30

    err_origen = ErrorDominio(codigo="ERR_PASO_1", detalle="falló validación")
    err_chain = (
        Ok(10)
        .bind(lambda _: Err(err_origen))
        .map(lambda x: x * 999)
    )
    assert err_chain == Err(err_origen)
    assert err_chain.unwrap_or(-1) == -1


def test_clasificacion_match_case_severidad() -> None:
    """Verifica clasificación de severidad con pattern matching estructural."""
    assert clasificar_severidad(-0.5) == NOTHING
    assert clasificar_severidad(0.0) == NOTHING
    assert clasificar_severidad(2.75) == Some(Severidad.MEDIA)
    assert clasificar_severidad(11.25) == Some(Severidad.ALTA)
    assert clasificar_severidad(24.0) == Some(Severidad.CRITICA)
    assert clasificar_severidad(46.5) == Some(Severidad.CRITICA)


def test_clasificacion_match_case_estado() -> None:
    """Verifica clasificación de estados de envío con match/case."""
    assert clasificar_estado_envio("en_transito", "ENV-1") == Ok(EstadoEnvio.EN_TRANSITO)
    assert clasificar_estado_envio("ENTREGADO", "ENV-1") == Ok(EstadoEnvio.ENTREGADO)
    assert clasificar_estado_envio("aduana", "ENV-1") == Ok(EstadoEnvio.ADUANA)
    assert clasificar_estado_envio("cancelado", "ENV-1") == Ok(EstadoEnvio.CANCELADO)

    invalido = clasificar_estado_envio("perdido", "ENV-99")
    assert isinstance(invalido, Err)
    assert invalido.error.codigo == "ERR_ESTADO_INVALIDO"


def test_parseo_fecha_utc_puro() -> None:
    """Verifica parseo de fecha ISO-8601 UTC sin excepciones."""
    ok = parsear_fecha_utc("2026-12-20T18:00:00Z", "ENV-1", "eta_utc")
    assert isinstance(ok, Ok)
    assert ok.value == datetime(2026, 12, 20, 18, 0, 0, tzinfo=timezone.utc)

    err = parsear_fecha_utc("fecha_invalida", "ENV-1007", "eta_utc")
    assert isinstance(err, Err)
    assert err.error.codigo == "ERR_PARSE_FECHA"
    assert err.error.tracking_id == "ENV-1007"


def test_closure_evaluador_sla() -> None:
    """Verifica el closure configurable crear_evaluador_sla con distintas tolerancias."""
    res_envio = parsear_envio(_envio_crudo_valido())  # 4.0 horas de retraso
    assert isinstance(res_envio, Ok)
    envio = res_envio.value

    evaluador_estricto = crear_evaluador_sla(tolerancia_horas=2.0, nombre_politica="ESTRICTA")
    evaluador_holgado = crear_evaluador_sla(tolerancia_horas=6.0, nombre_politica="HOLGADA")

    alerta = evaluador_estricto(envio)
    assert isinstance(alerta, Some)
    assert alerta.value.severidad == Severidad.MEDIA
    assert alerta.value.politica_aplicada == "ESTRICTA"

    assert evaluador_holgado(envio) == NOTHING


def test_pipeline_muestra_10_registros() -> None:
    """Ejecuta el pipeline completo sobre data/muestra_envios.json y valida contratos."""
    ruta = Path(__file__).resolve().parents[1] / "data" / "muestra_envios.json"
    resultado = ejecutar_pipeline(leer_json_lazy(ruta))

    assert resultado.metricas.total_recibidos == 10
    assert resultado.metricas.total_validos == 8
    assert resultado.metricas.total_cuarentena == 2

    # ENV-1007 (fecha inválida) y ENV-1008 (peso negativo) deben ir a cuarentena
    ids_cuarentena = tuple(e.tracking_id for e in resultado.cuarentena)
    assert ids_cuarentena == ("ENV-1007", "ENV-1008")

    # ENV-1005 (cancelado con actual_utc=null) es válido, pero con retraso Nothing
    env_1005 = tuple(e for e in resultado.envios_validos if e.tracking_id == "ENV-1005")[0]
    assert env_1005.actual_utc == NOTHING
    assert env_1005.retraso_horas == NOTHING
    assert resultado.metricas.total_con_reporte_actual == 7

    # Alertas esperadas con SLA_GENERAL (2.0h): ENV-1003 (46.5h CRITICA),
    # ENV-1004 (11.25h ALTA), ENV-1006 (2.75h MEDIA), ENV-1009 (23.0h ALTA)
    ids_alertas = tuple(a.tracking_id for a in resultado.alertas)
    assert ids_alertas == ("ENV-1003", "ENV-1004", "ENV-1006", "ENV-1009")
