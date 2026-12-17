"""Minimal route registry for defining API boundaries."""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Iterable


@dataclass(frozen=True, slots=True)
class Route:
    method: str
    path: str
    operation_id: str

    def __post_init__(self) -> None:
        method = self.method.upper()
        if method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
            raise ValueError("unsupported HTTP method")
        if not self.path.startswith("/") or " " in self.path:
            raise ValueError("path must be an absolute route path")
        if not self.operation_id.strip():
            raise ValueError("operation_id must be non-empty")
        object.__setattr__(self, "method", method)


class Router:
    """In-memory route registry; does not serve HTTP requests."""

    def __init__(self, routes: Iterable[Route] = ()) -> None:
        self._routes: dict[tuple[str, str], Route] = {}
        for route in routes:
            self.register(route)

    def register(self, route: Route) -> None:
        key = (route.method, route.path)
        if key in self._routes:
            raise ValueError(f"duplicate route: {route.method} {route.path}")
        self._routes[key] = route

    def resolve(self, method: str, path: str) -> Route | None:
        return self._routes.get((method.upper(), path))

    def routes(self) -> tuple[Route, ...]:
        return tuple(self._routes.values())
