"""The bus: the interface every app is handed, and the in-process binding
(BUS.md, *The bus*). `bus.mqtt` is the other binding. An app names `Bus` and
never a binding.
"""

from collections import deque
from collections.abc import Callable
from typing import Any, Protocol, cast

from bus.clock import Clock
from bus.inventory import AT, is_state_topic

Payload = dict[str, Any]
Handler = Callable[[str, Payload], None]

_Subscription = tuple[str, Handler]


class Bus(Protocol):
    """`clear` and `forget` are for loading another railroad: its rows go, and the
    app built on the last one stops answering."""

    @property
    def last_values(self) -> dict[str, Payload]: ...

    def subscribe(self, topic_filter: str, handler: Handler) -> None: ...

    def publish(self, topic: str, payload: Payload) -> None: ...

    def publish_text(self, topic: str, text: str) -> None:
        """A widget's text goes out raw: not JSON, not stamped, and retained on
        a state topic (control's ADR-0087 decision 4). The empty text clears
        the row."""
        ...

    def drain(self) -> None: ...

    def clear(self, topic: str) -> None: ...

    def forget(self) -> None: ...


class InProcessBus:
    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._subscriptions: list[_Subscription] = []
        self._queue: deque[tuple[str, Payload, _Subscription | None]] = deque()
        self._last_values: dict[str, Payload] = {}
        self._last_texts: dict[str, str] = {}

    @property
    def last_values(self) -> dict[str, Payload]:
        """Every state topic's last value, for an app that has to adopt its own
        before the first `drain`."""
        return dict(self._last_values)

    def subscribe(self, topic_filter: str, handler: Handler) -> None:
        validate_filter(topic_filter)
        subscription = (topic_filter, handler)
        self._subscriptions.append(subscription)
        for topic, payload in self._last_values.items():
            if matches(topic_filter, topic):
                self._queue.append((topic, payload, subscription))

    def publish(self, topic: str, payload: Payload) -> None:
        if is_state_topic(topic):
            payload = self._stamped(payload)
            self._last_values[topic] = payload
        self._queue.append((topic, payload, None))

    @property
    def last_texts(self) -> dict[str, str]:
        """The texts a broker would hold, by topic, for a test to read. No
        subscriber is handed one."""
        return dict(self._last_texts)

    def publish_text(self, topic: str, text: str) -> None:
        if not is_state_topic(topic):
            return
        if text:
            self._last_texts[topic] = text
        else:
            self._last_texts.pop(topic, None)

    def clear(self, topic: str) -> None:
        """Drops the retained value and tells no subscriber. Raises `ValueError`
        on an event topic."""
        if not is_state_topic(topic):
            raise ValueError(f"nothing is retained on {topic!r}")
        self._last_values.pop(topic, None)

    def forget(self) -> None:
        """Drops every subscription and everything queued. `last_values` is
        kept."""
        self._subscriptions.clear()
        self._queue.clear()

    def _stamped(self, payload: Payload) -> Payload:
        return stamped(payload, self._clock.now)

    def drain(self) -> None:
        while self._queue:
            topic, payload, target = self._queue.popleft()
            targets = [target] if target is not None else list(self._subscriptions)
            for topic_filter, handler in targets:
                if matches(topic_filter, topic):
                    handler(topic, payload)


def stamped(payload: Payload, at: float) -> Payload:
    """The payload with `at` first, in place of any `at` it came with. A payload
    that is not an object is returned as it came, unstamped."""
    given = cast(object, payload)
    if not isinstance(given, dict):
        return payload
    fields = cast(Payload, given)
    return {AT: at, **{k: v for k, v in fields.items() if k != AT}}


def validate_filter(topic_filter: str) -> None:
    # MQTT grammar: '#' only as the whole last level, '+' only as a whole level.
    levels = topic_filter.split("/")
    for i, level in enumerate(levels):
        if "#" in level and not (level == "#" and i == len(levels) - 1):
            raise ValueError(f"invalid filter {topic_filter!r}: misplaced '#'")
        if "+" in level and level != "+":
            raise ValueError(f"invalid filter {topic_filter!r}: misplaced '+'")


def matches(topic_filter: str, topic: str) -> bool:
    filter_levels = topic_filter.split("/")
    topic_levels = topic.split("/")
    for i, level in enumerate(filter_levels):
        if level == "#":
            return True
        if i >= len(topic_levels) or (level != "+" and level != topic_levels[i]):
            return False
    return len(topic_levels) == len(filter_levels)
