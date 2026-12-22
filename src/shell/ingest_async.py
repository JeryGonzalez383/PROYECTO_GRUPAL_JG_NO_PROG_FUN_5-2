"""Ingesta asíncrona y generadores lazy en la Imperative Shell.

Lee los registros desde ``data/muestra_envios.json``, los entrega como ``EnvioCrudo``
inmutables y ejecuta el pipeline puro del ``Functional Core``.
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Iterator

from src.core.models import EnvioCrudo, PoliticaSLA
from src.core.monads import Err, Ok, Result
from src.core.pipeline import ejecutar_pipeline
from src.shell.decorators import log_accion, medir_tiempo, reintentar
from src.shell.reporters import guardar_cuarentena, guardar_reporte, imprimir_resumen

RUTA_MUESTRA_DEFAULT = Path(__file__).resolve().parents[2] / "data" / "muestra_envios.json"
DIRECTORIO_SALIDA_DEFAULT = Path(__file__).resolve().parents[2] / "output"

POLITICAS_SLA_INICIALES: tuple[PoliticaSLA, ...] = (
    PoliticaSLA(nombre="SLA_LAPTOP_EXPRESS", tolerancia_horas=1.0, sku="SKU-LAP-01"),
    PoliticaSLA(nombre="SLA_CARRIER_B", tolerancia_horas=2.5, fuente="carrier_b_json"),
)


def _registro_a_envio_crudo(raw: dict[str, Any]) -> EnvioCrudo:
    """Convierte un diccionario JSON crudo en el DTO inmutable ``EnvioCrudo``."""
    return EnvioCrudo(
        tracking_id=str(raw.get("tracking_id", "DESCONOCIDO")),
        fuente=str(raw.get("fuente", "")),
        sku=str(raw.get("sku", "")),
        estado=str(raw.get("estado", "")),
        eta_utc=str(raw.get("eta_utc", "")),
        actual_utc=None if raw.get("actual_utc") is None else str(raw.get("actual_utc")),
        peso_kg=float(raw.get("peso_kg", 0.0)),
        monto=float(raw.get("monto", 0.0)),
        moneda=str(raw.get("moneda", "")),
    )


def leer_json_lazy(ruta: Path) -> Iterator[EnvioCrudo]:
    """Generador lazy que produce ``EnvioCrudo`` uno a uno desde un archivo JSON."""
    with ruta.open("r", encoding="utf-8") as archivo:
        registros: list[dict[str, Any]] = json.load(archivo)
    for registro in registros:
        yield _registro_a_envio_crudo(registro)


@log_accion("ingesta_fuente_json_async")
@medir_tiempo
@reintentar(intentos=3, espera_segundos=0.1)
async def _leer_fuente_async(ruta: Path) -> tuple[EnvioCrudo, ...]:
    """Simula ingesta asíncrona sin bloquear el event loop."""
    return await asyncio.to_thread(lambda: tuple(leer_json_lazy(ruta)))


@log_accion("ingestar_fuentes_async")
@medir_tiempo
async def ingestar_fuentes_async(
    rutas_json: tuple[Path, ...] = (RUTA_MUESTRA_DEFAULT,),
) -> tuple[EnvioCrudo, ...]:
    """Ingesta concurrentemente una o más fuentes usando ``asyncio.gather``."""
    tareas = (_leer_fuente_async(ruta) for ruta in rutas_json)
    resultados: list[Result[tuple[EnvioCrudo, ...], Any]] = await asyncio.gather(*tareas)

    envios_consolidados: tuple[EnvioCrudo, ...] = ()
    for res in resultados:
        match res:
            case Ok(value=lote):
                envios_consolidados = envios_consolidados + lote
            case Err(error=err):
                logging.getLogger("agregador_logistico.shell").error(
                    "Error de ingesta [%s]: %s", err.codigo, err.detalle
                )
    return envios_consolidados


async def ejecutar_aplicacion_async(
    ruta_entrada: Path = RUTA_MUESTRA_DEFAULT,
    directorio_salida: Path = DIRECTORIO_SALIDA_DEFAULT,
) -> None:
    """Punto de entrada de la Imperative Shell: ingesta → core puro → reportes."""
    envios_crudos = await ingestar_fuentes_async((ruta_entrada,))
    resultado = ejecutar_pipeline(envios_crudos, politicas_sla=POLITICAS_SLA_INICIALES)

    imprimir_resumen(resultado)
    guardar_reporte(resultado, directorio_salida / "reporte_metricas.json")
    guardar_cuarentena(resultado.cuarentena, directorio_salida / "cuarentena.json")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(ejecutar_aplicacion_async())


if __name__ == "__main__":
    main()
