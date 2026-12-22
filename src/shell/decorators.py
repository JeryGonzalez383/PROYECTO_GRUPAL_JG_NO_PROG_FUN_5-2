"""Decoradores funcionales para la capa impura (Imperative Shell).

Incluye medición de tiempo, logging estructurado y reintento controlado (sync y async).
Nunca se importan ni se aplican dentro de ``src/core/``.
"""

from __future__ import annotations

import asyncio
import functools
import inspect
import logging
import time
from typing import Any, Callable, ParamSpec, TypeVar

from src.core.models import ErrorDominio
from src.core.monads import Err, Ok, Result

P = ParamSpec("P")
R = TypeVar("R")

logger = logging.getLogger("agregador_logistico.shell")


def log_accion(
    nombre_accion: str | None = None,
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Registra el inicio y fin de una acción con efectos secundarios."""

    def decorador(fn: Callable[P, R]) -> Callable[P, R]:
        etiqueta = nombre_accion or fn.__qualname__

        if inspect.iscoroutinefunction(fn):

            @functools.wraps(fn)
            async def wrapper_async(*args: P.args, **kwargs: P.kwargs) -> Any:
                logger.info("[SHELL:INICIO] %s", etiqueta)
                resultado = await fn(*args, **kwargs)
                logger.info("[SHELL:FIN] %s", etiqueta)
                return resultado

            return wrapper_async  # type: ignore[return-value]

        @functools.wraps(fn)
        def wrapper_sync(*args: P.args, **kwargs: P.kwargs) -> R:
            logger.info("[SHELL:INICIO] %s", etiqueta)
            resultado = fn(*args, **kwargs)
            logger.info("[SHELL:FIN] %s", etiqueta)
            return resultado

        return wrapper_sync

    return decorador


def medir_tiempo(fn: Callable[P, R]) -> Callable[P, R]:
    """Mide y registra el tiempo de ejecución en milisegundos de una acción de la shell."""

    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def wrapper_async(*args: P.args, **kwargs: P.kwargs) -> Any:
            inicio = time.perf_counter()
            try:
                return await fn(*args, **kwargs)
            finally:
                duracion_ms = (time.perf_counter() - inicio) * 1000.0
                logger.info("[SHELL:TIMING] %s -> %.2f ms", fn.__qualname__, duracion_ms)

        return wrapper_async  # type: ignore[return-value]

    @functools.wraps(fn)
    def wrapper_sync(*args: P.args, **kwargs: P.kwargs) -> R:
        inicio = time.perf_counter()
        try:
            return fn(*args, **kwargs)
        finally:
            duracion_ms = (time.perf_counter() - inicio) * 1000.0
            logger.info("[SHELL:TIMING] %s -> %.2f ms", fn.__qualname__, duracion_ms)

    return wrapper_sync


def reintentar(
    intentos: int = 3,
    espera_segundos: float = 0.25,
    excepciones: tuple[type[BaseException], ...] = (OSError, TimeoutError, asyncio.TimeoutError),
) -> Callable[[Callable[P, Any]], Callable[P, Any]]:
    """Reintenta una acción impura ante fallos transitorios de I/O y devuelve ``Result``."""

    def decorador(fn: Callable[P, Any]) -> Callable[P, Any]:
        if inspect.iscoroutinefunction(fn):

            @functools.wraps(fn)
            async def wrapper_async(*args: P.args, **kwargs: P.kwargs) -> Result[Any, ErrorDominio]:
                ultimo_error = "Error desconocido en I/O"
                for intento in range(1, intentos + 1):
                    try:
                        valor = await fn(*args, **kwargs)
                        return Ok(valor)
                    except excepciones as exc:
                        ultimo_error = str(exc)
                        logger.warning(
                            "[SHELL:RETRY] %s intento %d/%d falló: %s",
                            fn.__qualname__,
                            intento,
                            intentos,
                            ultimo_error,
                        )
                        if intento < intentos:
                            await asyncio.sleep(espera_segundos)
                return Err(
                    ErrorDominio(
                        codigo="ERR_IO_RETRY_EXHAUSTED",
                        detalle=f"Falló tras {intentos} intentos: {ultimo_error}",
                        campo="io",
                    )
                )

            return wrapper_async

        @functools.wraps(fn)
        def wrapper_sync(*args: P.args, **kwargs: P.kwargs) -> Result[Any, ErrorDominio]:
            ultimo_error = "Error desconocido en I/O"
            for intento in range(1, intentos + 1):
                try:
                    valor = fn(*args, **kwargs)
                    return Ok(valor)
                except excepciones as exc:
                    ultimo_error = str(exc)
                    logger.warning(
                        "[SHELL:RETRY] %s intento %d/%d falló: %s",
                        fn.__qualname__,
                        intento,
                        intentos,
                        ultimo_error,
                    )
                    if intento < intentos:
                        time.sleep(espera_segundos)
            return Err(
                ErrorDominio(
                    codigo="ERR_IO_RETRY_EXHAUSTED",
                    detalle=f"Falló tras {intentos} intentos: {ultimo_error}",
                    campo="io",
                )
            )

        return wrapper_sync

    return decorador
