from __future__ import annotations

from typing import Any

from __runtime__ import Actor, Scope, runtime


def getSelf(name: str, screen: int = 0) -> Actor:
    return runtime.get_actor(name, screen=screen)


def getVar(name: str, self: Actor, scope: Scope = "auto") -> Any:
    return runtime.get_var(name, self, scope=scope)


def setVar(name: str, value: Any, self: Actor, scope: Scope = "auto") -> None:
    runtime.set_var(name, value, self, scope=scope)


def changeVar(name: str, delta: Any, self: Actor, scope: Scope = "auto") -> None:
    runtime.change_var(name, delta, self, scope=scope)
