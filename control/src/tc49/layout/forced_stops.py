"""The trains standing until their throttle sends `0` (#1421), and the forced
stops among them (GLOSSARY.md, **Forced stop**, #1972).

A train waits for a `0` from a forced stop, which is listed with its reason
and place, or from a lever refused as a reversal whose train then changed its
leading end, which is not listed. Either wait ends the same way, and the train
leaves the list with it.

`LayoutInterface` decides when a train starts and ends its wait, and publishes
the list `changed` returns on `state/forced_stops`. Nothing here reads the bus.
"""

from tc49.lib.payload import ForcedStop


class ForcedStops:
    """The waits for a throttle's `0`, and the list of forced stops."""

    def __init__(self) -> None:
        self._waiting: set[str] = set()
        # The forced stop of each waiting train that has one.
        self._listed: dict[str, ForcedStop] = {}
        # The list as it was last returned.
        self._said: dict[str, ForcedStop] = {}

    def force(self, train: str, reason: str, at: str) -> None:
        """A forced stop: the train waits, and is listed with `reason` and
        `at`."""
        self._waiting.add(train)
        self._listed[train] = ForcedStop(reason, at)

    def wait_unlisted(self, train: str) -> None:
        """A train a refused reversal stopped waits, and is not listed."""
        self._waiting.add(train)

    def end(self, train: str) -> None:
        """The train's wait ended, if it was in one."""
        self._waiting.discard(train)
        self._listed.pop(train, None)

    def end_all(self) -> None:
        """Every wait ended."""
        self._waiting.clear()
        self._listed.clear()

    def waits(self, train: str) -> bool:
        """Whether the train waits for its throttle's `0`."""
        return train in self._waiting

    def changed(self) -> list[dict[str, str]] | None:
        """The forced stops as `state/forced_stops` lists them, sorted by
        train, where the list differs from the one last returned, else None.
        The first list compared against is empty."""
        if self._listed == self._said:
            return None
        self._said = dict(self._listed)
        return [
            {"train": train, "reason": stop.reason, "at": stop.at}
            for train, stop in sorted(self._listed.items())
        ]
