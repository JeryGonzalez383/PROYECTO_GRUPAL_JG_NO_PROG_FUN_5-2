"""Tipos monádicos inmutables para manejo funcional de ausencia de valor y errores explícitos.

- ``Option[T]`` (``Some[T]`` | ``Nothing``): representa ausencia legítima de valor.
- ``Result[T, E]`` (``Ok[T, E]`` | ``Err[T, E]``): representa éxito o error explícito de dominio/parseo.

Sin efectos secundarios, sin mutación y sin bloques ``try/except``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Generic, TypeAlias, TypeVar

T = TypeVar("T")
U = TypeVar("U")
E = TypeVar("E")
F = TypeVar("F")


@dataclass(frozen=True, slots=True)
class Some(Generic[T]):
    """Representa la presencia de un valor inmutable dentro de un Option."""

    value: T

    def is_some(self) -> bool:
        return True

    def is_nothing(self) -> bool:
        return False

    def map(self, fn: Callable[[T], U]) -> Option[U]:
        return Some(fn(self.value))

    def bind(self, fn: Callable[[T], Option[U]]) -> Option[U]:
        return fn(self.value)

    def flat_map(self, fn: Callable[[T], Option[U]]) -> Option[U]:
        return self.bind(fn)

    def unwrap_or(self, default: T) -> T:
        return self.value


@dataclass(frozen=True, slots=True)
class Nothing:
    """Representa la ausencia explícita de valor dentro de un Option."""

    def is_some(self) -> bool:
        return False

    def is_nothing(self) -> bool:
        return True

    def map(self, fn: Callable[[T], U]) -> Option[U]:
        return self

    def bind(self, fn: Callable[[T], Option[U]]) -> Option[U]:
        return self

    def flat_map(self, fn: Callable[[T], Option[U]]) -> Option[U]:
        return self

    def unwrap_or(self, default: T) -> T:
        return default


Option: TypeAlias = Some[T] | Nothing
"""Unión algebraica que modela ausencia de valor sin usar ``None`` dispersos."""

NOTHING: Nothing = Nothing()


def nothing() -> Nothing:
    """Constructor helper para ``Nothing``."""
    return NOTHING


def option_from_nullable(value: T | None) -> Option[T]:
    """Convierte un valor opcional de Python (``T | None``) en ``Option[T]``."""
    return NOTHING if value is None else Some(value)


@dataclass(frozen=True, slots=True)
class Ok(Generic[T]):
    """Representa el resultado exitoso de un cálculo puro."""

    value: T

    def is_ok(self) -> bool:
        return True

    def is_err(self) -> bool:
        return False

    def map(self, fn: Callable[[T], U]) -> Result[U, E]:
        return Ok(fn(self.value))

    def map_err(self, fn: Callable[[E], F]) -> Result[T, F]:
        return Ok(self.value)

    def bind(self, fn: Callable[[T], Result[U, E]]) -> Result[U, E]:
        return fn(self.value)

    def flat_map(self, fn: Callable[[T], Result[U, E]]) -> Result[U, E]:
        return self.bind(fn)

    def unwrap_or(self, default: T) -> T:
        return self.value


@dataclass(frozen=True, slots=True)
class Err(Generic[E]):
    """Representa un error explícito de parseo o dominio sin lanzar excepciones."""

    error: E

    def is_ok(self) -> bool:
        return False

    def is_err(self) -> bool:
        return True

    def map(self, fn: Callable[[T], U]) -> Result[U, E]:
        return Err(self.error)

    def map_err(self, fn: Callable[[E], F]) -> Result[T, F]:
        return Err(fn(self.error))

    def bind(self, fn: Callable[[T], Result[U, E]]) -> Result[U, E]:
        return Err(self.error)

    def flat_map(self, fn: Callable[[T], Result[U, E]]) -> Result[U, E]:
        return self.bind(fn)

    def unwrap_or(self, default: T) -> T:
        return default


Result: TypeAlias = Ok[T] | Err[E]
"""Unión algebraica que modela éxito o error explícito de dominio/parseo."""
