from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar, Token
from typing import Iterator

_store_id: ContextVar[int | None] = ContextVar("bosla_store_id", default=None)


def current_store_id() -> int | None:
    return _store_id.get()


def set_store_id(store_id: int) -> Token:
    return _store_id.set(store_id)


def reset_store_id(token: Token) -> None:
    _store_id.reset(token)


@contextmanager
def store_scope(store_id: int) -> Iterator[None]:
    token = set_store_id(store_id)
    try:
        yield
    finally:
        reset_store_id(token)
