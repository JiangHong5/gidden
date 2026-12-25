from __future__ import annotations

from dataclasses import dataclass, field
import threading
import time
import traceback
from typing import Any, Callable, Iterable, Literal


Scope = Literal["auto", "global", "private"]


class VariableNotFoundError(KeyError):
    """Raised when generated code asks for a variable that does not exist."""


class AmbiguousVariableError(LookupError):
    """Raised when a global and private variable have the same display name."""


class Global:
    """Project-wide variable storage."""

    def __init__(self, vars: Iterable[str] | dict[str, Any] = ()):
        self._lock = threading.RLock()
        if isinstance(vars, dict):
            self._vars = dict(vars)
        else:
            self._vars = {name: 0 for name in vars}

    def hasVar(self, name: str) -> bool:
        with self._lock:
            return name in self._vars

    def getVar(self, name: str) -> Any:
        with self._lock:
            try:
                return self._vars[name]
            except KeyError as exc:
                raise VariableNotFoundError(f"全局变量不存在: {name!r}") from exc

    def setVar(self, name: str, value: Any) -> None:
        with self._lock:
            if name not in self._vars:
                raise VariableNotFoundError(f"全局变量不存在: {name!r}")
            self._vars[name] = value

    def changeVar(self, name: str, delta: Any) -> None:
        with self._lock:
            if name not in self._vars:
                raise VariableNotFoundError(f"全局变量不存在: {name!r}")
            self._vars[name] += delta


@dataclass
class _ConditionEvent:
    owner: "Actor"
    callback: Callable[[], Any]
    condition: Callable[[], Any]
    last_value: bool = False

@dataclass(eq=False)
class ScriptTask:
    owner: Actor
    callback: Callable[[], Any]

    thread: threading.Thread | None = field(
        default=None, init=False
    )

    cancelled: threading.Event = field(
        default_factory=threading.Event,
        init=False
    )

    finished: threading.Event = field(
        default_factory=threading.Event,
        init=False
    )

    def cancel(self) -> None:
        self.cancelled.set()

    def wait(self, timeout: float | None = None) -> bool:
        return self.finished.wait(timeout)

    @property
    def is_running(self) -> bool:
        return (
            self.thread is not None
            and self.thread.is_alive()
        )

class Actor:
    """A runtime actor. Generated actor scripts register events on this object."""

    def __init__(self, name: str, screen: int, runtime: "Runtime"):
        self.name = name
        self.screen = screen
        self._runtime = runtime
        self._private_vars: dict[str, Any] = {}
        self._lock = threading.RLock()

    def __repr__(self) -> str:
        return f"Actor(name={self.name!r}, screen={self.screen})"

    # ---------- private variables ----------
    def define_private_vars(self, vars: Iterable[str] | dict[str, Any]) -> None:
        """Declare private variables. Existing values are preserved."""
        with self._lock:
            if isinstance(vars, dict):
                for name, value in vars.items():
                    self._private_vars.setdefault(name, value)
            else:
                for name in vars:
                    self._private_vars.setdefault(name, 0)

    def has_private_var(self, name: str) -> bool:
        with self._lock:
            return name in self._private_vars

    def get_private_var(self, name: str) -> Any:
        with self._lock:
            try:
                return self._private_vars[name]
            except KeyError as exc:
                raise VariableNotFoundError(
                    f"角色 {self.name!r} 的私有变量不存在: {name!r}"
                ) from exc

    def set_private_var(self, name: str, value: Any) -> None:
        with self._lock:
            if name not in self._private_vars:
                raise VariableNotFoundError(
                    f"角色 {self.name!r} 的私有变量不存在: {name!r}"
                )
            self._private_vars[name] = value

    def change_private_var(self, name: str, delta: Any) -> None:
        with self._lock:
            if name not in self._private_vars:
                raise VariableNotFoundError(
                    f"角色 {self.name!r} 的私有变量不存在: {name!r}"
                )
            self._private_vars[name] += delta

    # ---------- event registration ----------
    def register_when_start(self, callback: Callable[[], Any]) -> None:
        self._runtime.register_when_start(self, callback)

    def register_when(
        self,
        callback: Callable[[], Any],
        condition: Callable[[], Any],
    ) -> None:
        self._runtime.register_when(self, callback, condition)

    def register_when_be_clicked(
        self,
        callback: Callable[[], Any],
        actor: "Actor | str | None" = None,
    ) -> None:
        target = self if actor is None else actor
        self._runtime.register_when_be_clicked(self, callback, target)
    
    def register_when_get_signal(
        self,
        signal: str,
        callback: Callable[[], Any],
    ) -> None:
        self._runtime.register_when_get_signal(self, signal, callback)
        
    def send_signal(
        self,
        signal: str,
    ) -> None:
        self._runtime.emit_signal(signal)


class Runtime:
    """Small event runtime used by generated Python scripts.

    Event callbacks run in daemon threads so a blocking callback does not freeze
    the condition-polling loop. This is a practical first implementation for the
    plain ``def when_*`` syntax. A future VM/coroutine scheduler can replace this
    dispatcher without changing generated registration calls.
    """

    def __init__(self):
        self.globe: Global | None = None
        self._actors: dict[tuple[int, str], Actor] = {}
        self._start_events: list[tuple[Actor, Callable[[], Any]]] = []
        self._condition_events: list[_ConditionEvent] = []
        self._click_events: dict[tuple[int, str], list[tuple[Actor, Callable[[], Any]]]] = {}
        self._signal_events: dict[str, list[tuple[Actor, Callable[[], Any]]]] = {}
        self._tasks: list[ScriptTask] = []
        self._errors: list[BaseException] = []
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._started = False

    # ---------- project setup ----------
    def set_global(self, globe: Global) -> None:
        self.globe = globe

    def create_actor(self, name: str, screen: int = 0) -> Actor:
        key = (screen, name)
        with self._lock:
            if key in self._actors:
                raise ValueError(f"角色已存在: name={name!r}, screen={screen}")
            actor = Actor(name=name, screen=screen, runtime=self)
            self._actors[key] = actor
            return actor

    def get_actor(self, name: str, screen: int = 0) -> Actor:
        try:
            return self._actors[(screen, name)]
        except KeyError as exc:
            raise LookupError(f"找不到角色: name={name!r}, screen={screen}") from exc

    @property
    def actors(self) -> tuple[Actor, ...]:
        return tuple(self._actors.values())

    # ---------- variables ----------
    def get_var(self, name: str, actor: Actor, scope: Scope = "auto") -> Any:
        globe = self._require_global()

        if scope == "global":
            return globe.getVar(name)
        if scope == "private":
            return actor.get_private_var(name)
        if scope != "auto":
            raise ValueError(f"未知变量作用域: {scope!r}")

        in_global = globe.hasVar(name)
        in_private = actor.has_private_var(name)

        if in_global and in_private:
            raise AmbiguousVariableError(
                f"变量 {name!r} 同时存在于全局和角色 {actor.name!r} 中；"
                "代码生成器应显式传 scope='global' 或 scope='private'。"
            )
        if in_global:
            return globe.getVar(name)
        if in_private:
            return actor.get_private_var(name)
        raise VariableNotFoundError(
            f"变量不存在: {name!r}（角色={actor.name!r}, screen={actor.screen}）"
        )

    def set_var(self, name: str, value: Any, actor: Actor, scope: Scope = "auto") -> None:
        target = self._resolve_var_scope(name, actor, scope)
        if target == "global":
            self._require_global().setVar(name, value)
        else:
            actor.set_private_var(name, value)

    def change_var(self, name: str, delta: Any, actor: Actor, scope: Scope = "auto") -> None:
        target = self._resolve_var_scope(name, actor, scope)
        if target == "global":
            self._require_global().changeVar(name, delta)
        else:
            actor.change_private_var(name, delta)

    def _resolve_var_scope(self, name: str, actor: Actor, scope: Scope) -> Literal["global", "private"]:
        globe = self._require_global()
        if scope == "global":
            if not globe.hasVar(name):
                raise VariableNotFoundError(f"全局变量不存在: {name!r}")
            return "global"
        if scope == "private":
            if not actor.has_private_var(name):
                raise VariableNotFoundError(
                    f"角色 {actor.name!r} 的私有变量不存在: {name!r}"
                )
            return "private"
        if scope != "auto":
            raise ValueError(f"未知变量作用域: {scope!r}")

        in_global = globe.hasVar(name)
        in_private = actor.has_private_var(name)
        if in_global and in_private:
            raise AmbiguousVariableError(
                f"变量 {name!r} 同时存在于全局和角色 {actor.name!r} 中；"
                "请显式指定作用域。"
            )
        if in_global:
            return "global"
        if in_private:
            return "private"
        raise VariableNotFoundError(f"变量不存在: {name!r}")

    def _require_global(self) -> Global:
        if self.globe is None:
            raise RuntimeError("Global 尚未初始化；请先在 __starter__.py 中调用 runtime.set_global(...)。")
        return self.globe

    # ---------- events ----------
    def register_when_start(self, owner: Actor, callback: Callable[[], Any]) -> None:
        self._validate_callback(callback)
        self._start_events.append((owner, callback))

    def register_when(
        self,
        owner: Actor,
        callback: Callable[[], Any],
        condition: Callable[[], Any],
    ) -> None:
        self._validate_callback(callback)
        self._validate_callback(condition)
        self._condition_events.append(
            _ConditionEvent(owner=owner, callback=callback, condition=condition)
        )

    def register_when_be_clicked(
        self,
        owner: Actor,
        callback: Callable[[], Any],
        target: Actor | str,
    ) -> None:
        self._validate_callback(callback)
        if isinstance(target, str):
            target = self.get_actor(target, screen=owner.screen)
        key = (target.screen, target.name)
        self._click_events.setdefault(key, []).append((owner, callback))

    def emit_click(self, actor: Actor | str, screen: int = 0) -> None:
        if isinstance(actor, str):
            actor = self.get_actor(actor, screen=screen)
        for owner, callback in tuple(self._click_events.get((actor.screen, actor.name), ())):
            self._spawn(owner, callback)

    def register_when_get_signal(
        self,
        owner: Actor,
        signal: str,
        callback: Callable[[], Any],
    ) -> None:
        self._validate_callback(callback)
        self._signal_events.setdefault(signal, []).append((owner, callback))
        
    def emit_signal(
        self,
        signal: str,
    ) -> None:
        for owner, callback in tuple(self._signal_events.get(signal, ())):
            self._spawn(owner, callback)

    def start(self) -> None:
        """Fire green-flag/start events once."""
        if self._started:
            return
        self._started = True
        self._stop_event.clear()
        for owner, callback in tuple(self._start_events):
            self._spawn(owner, callback)

    def tick(self) -> None:
        """Poll conditional hat blocks once, using False -> True edge triggering."""
        for event in tuple(self._condition_events):
            try:
                current = bool(event.condition())
            except BaseException as exc:  # keep the runtime alive and surface the error
                self._record_error(exc)
                continue

            if current and not event.last_value:
                self._spawn(event.owner, event.callback)
            event.last_value = current

    def run_forever(self, fps: float = 60.0, auto_stop_when_idle: bool = False) -> None:
        """Run the minimal event loop until Ctrl+C or ``stop()``."""
        if fps <= 0:
            raise ValueError("fps 必须大于 0")
        self.start()
        interval = 1.0 / fps
        try:
            while not self._stop_event.is_set():
                began = time.perf_counter()
                self.tick()
                if auto_stop_when_idle and self.all_tasks_finished():
                    self.stop()
                    break
                remaining = interval - (time.perf_counter() - began)
                if remaining > 0:
                    self._stop_event.wait(remaining)
        except KeyboardInterrupt:
            self.stop()

    def stop(self) -> None:
        self._stop_event.set()
        self._started = False

    @property
    def errors(self) -> tuple[BaseException, ...]:
        return tuple(self._errors)

    # ---------- task dispatch ----------
    def _spawn(self, owner: Actor, callback: Callable[[], Any]) -> ScriptTask:
        task = ScriptTask(owner=owner, callback=callback)
        task.thread = threading.Thread(
            target=self._safe_call,
            args=(task,),
            daemon=True,
            name=f"gidden:{owner.name}:{getattr(callback, '__name__', 'event')}",
        )
        with self._lock:
            self._tasks.append(task)

            try:
                task.thread.start()
            except BaseException:
                self._tasks.remove(task)
                task.finished.set()
                raise

        return task

    def _safe_call(self, task: ScriptTask) -> None:
        try:
            if not task.cancelled.is_set():
                task.callback()

        except BaseException as exc:
            self._record_error(exc)

        finally:
            with self._lock:
                self._tasks.remove(task)
                task.finished.set()

    def _record_error(self, exc: BaseException) -> None:
        self._errors.append(exc)
        traceback.print_exception(type(exc), exc, exc.__traceback__)

    @staticmethod
    def _validate_callback(callback: Callable[[], Any]) -> None:
        if not callable(callback):
            raise TypeError(f"事件回调必须可调用，得到: {callback!r}")
        
    @property
    def tasks(self) -> tuple[ScriptTask, ...]:
        with self._lock:
            return tuple(self._tasks)

    def all_tasks_finished(self) -> bool:
        with self._lock:
            return not self._tasks

    def cancel_all_tasks(self) -> None:
        with self._lock:
            for task in self._tasks:
                task.cancel()

    def cancel_actor_tasks(self, actor: Actor) -> None:
        with self._lock:
            for task in self._tasks:
                if task.owner is actor:
                    task.cancel()


runtime = Runtime()
