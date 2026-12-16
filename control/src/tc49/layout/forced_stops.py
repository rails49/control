"""The trains standing until their throttle sends `0`, and the forced stops
among them.

A forced stop is listed with its reason and place. A lever refused as a
reversal whose train then changed its leading end waits too, and is not listed.
"""

from tc49.lib.payload import ForcedStop


class ForcedStops:
    def __init__(self) -> None:
        self._waiting: set[str] = set()
        self._listed: dict[str, ForcedStop] = {}
        self._said: dict[str, ForcedStop] = {}

    def force(self, train: str, reason: str, at: str) -> None:
        self._waiting.add(train)
        self._listed[train] = ForcedStop(reason, at)

    def wait_unlisted(self, train: str) -> None:
        self._waiting.add(train)

    def end(self, train: str) -> None:
        self._waiting.discard(train)
        self._listed.pop(train, None)

    def end_all(self) -> None:
        self._waiting.clear()
        self._listed.clear()

    def waits(self, train: str) -> bool:
        return train in self._waiting

    def changed(self) -> list[dict[str, str]] | None:
        """The list for `state/forced_stops`, sorted by train, or None where it
        is as it was when last returned. The first one compared is empty."""
        if self._listed == self._said:
            return None
        self._said = dict(self._listed)
        return [
            {"train": train, "reason": stop.reason, "at": stop.at}
            for train, stop in sorted(self._listed.items())
        ]
