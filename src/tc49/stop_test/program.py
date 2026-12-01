"""The stop test's bus side: what it reads, what it publishes and when."""

from dataclasses import dataclass

from tc49.lib.layout import Layout
from tc49.lib.roster import LOCOMOTIVE, Roster


@dataclass(frozen=True)
class Plan:
    """What one stop test does: drive `train` of `railroad` between the two
    `blocks` at `speed_kmh`, for `runs` runs. `sensors` maps each end of the
    two blocks to the name its sensor goes by, the id occupancy-service knows
    it by, and `scale` is the one `tc49/layout/state/settings` says."""

    railroad: str
    train: str
    roster: Roster
    blocks: tuple[str, str]
    speed_kmh: float
    runs: int
    layout: Layout
    sensors: dict[str, str]
    scale: str

    @property
    def addr(self) -> str | None:
        """The address of the train's one locomotive with an address, the
        train `layout` times a pass for: None where the roster has no such
        train, or the train has no such car or more than one."""
        addresses = self._addresses()
        return addresses[0] if addresses is not None and len(addresses) == 1 else None

    def _addresses(self) -> list[str] | None:
        made_up = self.roster.trains.get(self.train)
        if made_up is None:
            return None
        return [
            coupled.car.addr
            for coupled in made_up.cars
            if coupled.car.kind == LOCOMOTIVE and coupled.car.addr
        ]
