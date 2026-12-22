"""Reportadores de salida en la Imperative Shell (consola, reporte JSON y cuarentena)."""

from __future__ import annotations

import json
from pathlib import Path

from src.core.models import ErrorDominio, ResultadoProcesamiento
from src.shell.decorators import log_accion, medir_tiempo


def _serializar_resultado(resultado: ResultadoProcesamiento) -> dict[str, object]:
    """Convierte el DTO inmutable ``ResultadoProcesamiento`` en un dict serializable a JSON."""
    m = resultado.metricas
    return {
        "metricas": {
            "total_recibidos": m.total_recibidos,
            "total_validos": m.total_validos,
            "total_cuarentena": m.total_cuarentena,
            "total_con_reporte_actual": m.total_con_reporte_actual,
            "total_retrasados": m.total_retrasados,
            "total_alertas": m.total_alertas,
            "monto_total_usd": m.monto_total_usd,
            "peso_total_kg": m.peso_total_kg,
            "retraso_promedio_horas": m.retraso_promedio_horas,
            "alertas_por_severidad": dict(m.alertas_por_severidad),
            "envios_por_estado": dict(m.envios_por_estado),
        },
        "alertas": [
            {
                "tracking_id": a.tracking_id,
                "fuente": a.fuente,
                "sku": a.sku,
                "estado": a.estado.value,
                "retraso_horas": a.retraso_horas,
                "tolerancia_sla_horas": a.tolerancia_sla_horas,
                "politica_aplicada": a.politica_aplicada,
                "severidad": a.severidad.value,
            }
            for a in resultado.alertas
        ],
    }


@log_accion("guardar_reporte")
@medir_tiempo
def guardar_reporte(resultado: ResultadoProcesamiento, ruta_salida: Path) -> Path:
    """Exporta métricas y alertas consolidadas a un archivo JSON."""
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    with ruta_salida.open("w", encoding="utf-8") as archivo:
        json.dump(_serializar_resultado(resultado), archivo, indent=2, ensure_ascii=False)
    return ruta_salida


@log_accion("guardar_cuarentena")
@medir_tiempo
def guardar_cuarentena(cuarentena: tuple[ErrorDominio, ...], ruta_salida: Path) -> Path:
    """Exporta los errores explícitos de parseo/dominio con trazabilidad a cuarentena JSON."""
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    datos = [
        {
            "tracking_id": e.tracking_id,
            "campo": e.campo,
            "codigo": e.codigo,
            "detalle": e.detalle,
        }
        for e in cuarentena
    ]
    with ruta_salida.open("w", encoding="utf-8") as archivo:
        json.dump(datos, archivo, indent=2, ensure_ascii=False)
    return ruta_salida


@log_accion("imprimir_resumen")
def imprimir_resumen(resultado: ResultadoProcesamiento) -> None:
    """Muestra por consola el resumen de procesamiento, alertas y cuarentena."""
    m = resultado.metricas
    print("\n=== AGREGADOR LOGÍSTICO FP — RESUMEN DE EJECUCIÓN ===")
    print(f"Recibidos: {m.total_recibidos} | Válidos: {m.total_validos} | Cuarentena: {m.total_cuarentena}")
    print(f"Con reporte actual: {m.total_con_reporte_actual} | Retrasados: {m.total_retrasados} | Alertas: {m.total_alertas}")
    print(f"Monto total (USD): {m.monto_total_usd:.2f} | Peso total (kg): {m.peso_total_kg:.2f}")
    print(f"Retraso promedio (h): {m.retraso_promedio_horas:.2f}")

    print("\n--- Alertas emitidas ---")
    if not resultado.alertas:
        print("Sin alertas de retraso.")
    for a in resultado.alertas:
        print(
            f"  [{a.severidad.value}] {a.tracking_id} ({a.sku}, {a.estado.value}) "
            f"retraso={a.retraso_horas:.2f}h > SLA {a.tolerancia_sla_horas:.2f}h ({a.politica_aplicada})"
        )

    print("\n--- Cola de cuarentena ---")
    if not resultado.cuarentena:
        print("Sin registros en cuarentena.")
    for e in resultado.cuarentena:
        print(f"  [{e.codigo}] {e.tracking_id} ({e.campo}): {e.detalle}")
    print("=====================================================\n")
