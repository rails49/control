"""A join from the drop to "joined" (#2135), on one bus with the dispatcher,
the scheduler and the simulator as the layout binding, and a store on a real
socket, with `tc49.lib.invariants` held after every message.

`goods` stands in `up_e` and `ore` in `yard_w`, the siding, on
`crossover-yard`. `goods` is dropped on `yard_w` to join `ore`, routed to
`dn_w`, granted its last move, and said to have joined. No allocation row
names one block for two trains, the store's roster holds `goods` with both
trains' cars and no `ore`, and `state/facing` gives `goods` the facing of a
train that came into `yard_w` by that move.
"""

import shutil
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from bus.bus import Payload

from tc49.bench.runner import Assembly, assemble_live
from tc49.lib.documents import (
    Documents,
    adding_train,
    joining_trains,
    reread_roster,
)
from tc49.lib.scenario import TrainSpec
from tc49.store import AssetStore
from tc49.store.server import make_server
from tests.harness import ASSETS, catalogued, events, press, ticks
from tests.invariants import check

RAILROAD = "crossover-yard"
ALLOCATION = "tc49/dispatch/state/allocation"
FACING = "tc49/schedule/state/facing"
REQUEST_WANTED = "tc49/schedule/request_wanted"
REQUEST_SUBMITTED = "tc49/dispatch/request_submitted"
ARRIVAL_WANTED = "tc49/dispatch/arrival_wanted"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """An installation with `crossover-yard`, its roster given `goods` and
    `ore`, one car each."""
    catalogued(tmp_path)
    (tmp_path / "layouts").mkdir()
    shutil.copy(
        ASSETS / "layouts" / f"{RAILROAD}.drawing.yaml",
        tmp_path / "layouts" / f"{RAILROAD}.drawing.yaml",
    )
    roster = yaml.safe_load(
        (ASSETS / "layouts" / f"{RAILROAD}.roster.yaml").read_text()
    )
    for name in ("goods", "ore"):
        roster["cars"][f"{name}_car"] = {"model": "bench-600"}
        roster["trains"][name] = {"cars": [{"car": f"{name}_car"}], "colour": "navy"}
    (tmp_path / "layouts" / f"{RAILROAD}.roster.yaml").write_text(yaml.dump(roster))
    return tmp_path


@pytest.fixture
def url(root: Path) -> Iterator[str]:
    server = make_server(root, port=0)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def on_one_bus(url: str, goods: str) -> Assembly:
    """The assembly with its store, `goods` in `up_e` facing `goods` and
    `ore` in `yard_w`."""
    said: list[str] = []
    documents = Documents(url, log=said.append, first_backoff_s=0.01)
    assembly = assemble_live(
        documents.layout(RAILROAD),
        documents.roster(RAILROAD),
        {"goods": TrainSpec("up_e", goods), "ore": TrainSpec("yard_w", "A-to-B")},
        reread=reread_roster(documents, RAILROAD, said.append),
        add_train=adding_train(documents, RAILROAD, said.append),
        join=joining_trains(documents, RAILROAD, said.append),
    )
    check(assembly)
    return assembly


def one_train_a_block(assembly: Assembly) -> None:
    for row in events(assembly.trace, "allocation"):
        blocks = list(row["trains"].values())
        assert len(blocks) == len(set(blocks)), row["trains"]


def joined(assembly: Assembly) -> None:
    """The join's last move granted, and "joined" said for it."""
    ticks(assembly, 20)
    [submitted] = events(assembly.trace, "request_submitted")
    assert events(assembly.trace, "move_granted")[-1]["into"] == "yard_w"
    press(assembly, ARRIVAL_WANTED, {"id": submitted["id"]})


def cars(root: Path) -> dict[str, Any]:
    return AssetStore(root).roster_document(RAILROAD)["trains"]


def test_a_dropped_train_joins_the_train_in_the_siding(url: str, root: Path) -> None:
    """`goods` nose-first into `yard_w` by its B end faces `B-to-A`."""
    assembly = on_one_bus(url, "B-to-A")
    press(
        assembly, REQUEST_WANTED, {"train": "goods", "dest": ["yard_w"], "join": "ore"}
    )

    joined(assembly)

    one_train_a_block(assembly)
    last = assembly.bus.last_values
    assert last[ALLOCATION]["trains"]["goods"] == "yard_w"
    assert "ore" not in last[ALLOCATION]["trains"]
    trains = cars(root)
    assert "ore" not in trains
    assert [car["car"] for car in trains["goods"]["cars"]] == ["ore_car", "goods_car"]
    assert "ore" not in last[FACING]["facing"]
    assert last[FACING]["facing"]["goods"] == "yard_w.B-to-A"


def test_a_propelled_train_joins_and_faces_the_end_it_came_in_by(
    url: str, root: Path
) -> None:
    """`goods` facing `A-to-B` in `up_e` and sent out by `up_e.A`: its tail
    meets `ore`, and it faces `A-to-B` in `yard_w`."""
    assembly = on_one_bus(url, "A-to-B")
    submitted: Payload = {
        "id": "goods-1",
        "train": "goods",
        "depart": "up_e.A",
        "dest": ["yard_w.A", "yard_w.B"],
        "join": "ore",
    }
    press(assembly, REQUEST_SUBMITTED, submitted)

    joined(assembly)

    one_train_a_block(assembly)
    assert "ore" not in cars(root)
    assert assembly.bus.last_values[FACING]["facing"]["goods"] == "yard_w.A-to-B"
