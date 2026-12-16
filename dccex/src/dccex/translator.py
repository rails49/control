"""The translator between the device vocabulary and the command station, on the
bus and on one TCP connection to `dccex-usb`.

What it sends and publishes:
[docs/dccex/README.md](../../docs/dccex/README.md)."""

import asyncio
import contextlib
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import NamedTuple, cast

from bus.bus import Bus, Payload
from bus.inventory import MAIN, OFF, ON, device_topic, split_device

from dccex import commands, replies, script
from dccex.journal import Journal, Line
from dccex.rows import (
    CvRequest,
    clock,
    commanded_power,
    cv_request,
    desired_aspect,
    desired_function,
    desired_position,
    desired_speed,
    readable_id,
)
from dccex.store import Scripts, Unanswered

_log = logging.getLogger(__name__)

ID = "dccex"
"""The id on the link row where this app is given no other."""

HOST = "mirror"
PORT = 2560

RAILROAD = "tc49/layout/state/railroad"

WANTED = "tc49/layout/state/wanted/#"

WANTED_TRACTION = "tc49/layout/state/wanted/traction"
WANTED_FUNCTION = "tc49/layout/state/wanted/function"
WANTED_POINT = "tc49/layout/state/wanted/point"
WANTED_SIGNAL = "tc49/layout/state/wanted/signal"
WANTED_TRACK = "tc49/layout/state/wanted/track"

ALIVE_CONFIRMED = "tc49/layout/alive_confirmed"

CLOCK = "tc49/layout/state/clock"

CV_ASKED = "tc49/layout/cv_asked"

CV_ANSWERED = "tc49/layout/cv_answered"

CV_LIMIT_S = 10.0
"""How long a programming command may go without a reply. Checked once a poll,
so the answer comes up to a poll later."""

SCRIPT_ROW = {
    WANTED_TRACK: script.ROW_POWER,
    WANTED_POINT: script.ROW_POINT,
    WANTED_SIGNAL: script.ROW_SIGNAL,
    WANTED_TRACTION: script.ROW_TRACTION,
    WANTED_FUNCTION: script.ROW_FUNCTION,
}
"""The script's word for each row. The bus carries the railroad's power on
`wanted/track`."""

WANTED_BY_ROW = {row: topic for topic, row in SCRIPT_ROW.items()}

REPORTED_EVENT = {
    script.ROW_POWER: script.REPORTED_POWER,
    script.ROW_POINT: script.REPORTED_POINT,
    script.DISTRICT: script.REPORTED_DISTRICT,
}
"""The event that fires on a change of each row `t.reported` reads."""

TEXT = "tc49/ui/state/text"

TRIPPED = "tripped"
ALERT = "alert"
UNKNOWN = "unknown"
"""The states of a district beside `on` and `off`: cut by the station, near its
limit, and not read because the link is gone."""

DEVICE_TRACK = "tc49/layout/state/device/track"
DEVICE_LINK = "tc49/layout/state/device/link"
DEVICE_POINT = "tc49/layout/state/device/point"

UP = "up"
DOWN = "down"

UNREACHABLE_REASON = "DCC-EX not reachable"
"""The supply's reason, and a CV request's failure, while the link is down."""

STOPPED = "stopped"
CLOSED = "closed"
SILENT = "silent"
"""Why the link went down: this app shutting down, the mirror closing the
connection, or the station not answering the poll."""

POLL_S = 1.0
"""How often the station is asked what it is doing."""

MISSED_POLLS = 10
"""How many polls may go unanswered before the link is lowered. `layout` turns
the power off on any `down`, so a low number stops a running railroad."""

STASH_POLLS = 10
"""How many polls of a connection may go by with no answer about the stash
before the log says that a restart will not be seen."""

SCRIPT_S = 5.0
"""How often the store is asked for the current railroad's script."""

FIRST_BACKOFF_S = 0.5
MAX_BACKOFF_S = 8.0

READ_SIZE = 4096


Connect = Callable[[], Awaitable[tuple[asyncio.StreamReader, asyncio.StreamWriter]]]

Now = Callable[[], float]
"""A monotonic clock, in seconds."""


class Asked(NamedTuple):
    """What the store answered: the script's text, None where the railroad has
    none, or in `away` why it did not answer."""

    text: str | None
    away: str | None


class Sent(NamedTuple):
    """The programming command outstanding. `number` is the second of the two
    numbers it carried."""

    request: CvRequest
    number: int
    at: float


class Wanted(NamedTuple):
    """One desired value, and this app's own command for it."""

    row: str
    address: str
    payload: Payload
    default: bytes


class District(NamedTuple):
    """What the station last said about one district. A field is None where it
    has not said.

    `state` is `on`, `off`, `tripped`, `alert` or `unknown`, `mode` is the word
    `<=` takes, and `limit` is in mA."""

    state: str | None
    mode: str | None
    limit: int | None


UNREAD = District(UNKNOWN, None, None)
"""A district whose station can no longer be heard."""


class Event:
    """What a handler is handed: the event that fired, and what it may do about
    it. Every handler of one firing gets the same `Event`."""

    def __init__(
        self,
        row: str,
        address: str | None,
        *,
        sends: Callable[[bytes], None],
        texts: Callable[[str, str], None],
        points: Callable[[str, str], None],
        default: bytes | None,
        wanted: dict[str, "Wanted"],
        reported: dict[tuple[str, str], object],
        message: str | None = None,
    ) -> None:
        self.row = row
        """In the script's words."""
        self.address = address
        """None where the row has none."""
        self.message = message
        """The station's message verbatim on `reported_message`, else None."""
        self.sent_default = False
        self._sends = sends
        self._texts = texts
        self._points = points
        self._default = default
        self._wanted = wanted
        self._reported = reported

    def default(self) -> None:
        """Send this app's own command for the value that fired, once per
        firing. Sends nothing for `start` or a report."""
        if self.sent_default or self._default is None:
            return
        self.sent_default = True
        self._sends(self._default)

    def send(self, text: str) -> None:
        """Send one raw `<…>` message to the station."""
        self._sends(text.strip().encode())

    def text(self, name: str, value: str) -> None:
        """Post `value` as the text the widget `name` shows, unless it is the
        last text posted there. Raises on a value that is not a string, and on
        a name that is empty or holds `/`, `+` or `#`."""
        self._texts(name, value)

    def point(self, address: str, position: str) -> None:
        """Report on the bus that a point lies `closed` or `thrown`, unless
        that was its last report. Sends nothing to the station. Raises on any
        other position, and on an address that is empty or holds `/`, `+` or
        `#`."""
        self._points(address, position)

    def desired(self, row: str, address: str | None = None) -> object | None:
        """What the bus last wanted of one device, or None where it has not
        said. Raises on a row that is not in `script.DESIRED_ROWS`."""
        if row not in script.DESIRED_ROWS:
            raise ValueError(
                f"'{row}' is no desired value: the rows are"
                f" {', '.join(script.DESIRED_ROWS)}"
            )
        held = self._wanted.get(_topic(row, address))
        return None if held is None else _value(held)

    def reported(self, row: str, address: str | None = None) -> object | None:
        """What the station last said about one thing, or None where it has not
        said. Raises on a row that is not in `REPORTED_EVENT`. Reports are
        cleared when the link goes down or the station restarts, and a district
        then reads `unknown`.

        `power` is by track, with no address for the line that names none, and
        `district` by letter. `point` is by the station's turnout id, which is
        not the accessory number a point is commanded by."""
        if row not in REPORTED_EVENT:
            raise ValueError(
                f"'{row}' is nothing the station reports: the rows are"
                f" {', '.join(REPORTED_EVENT)}"
            )
        return self._reported.get((row, address or ""))


class DccEx:
    """The translator. Run `run()` and `following()` on the thread that drains
    the bus, and await `shutdown()` before the loop ends. The process has to
    end when `following()` returns."""

    def __init__(
        self,
        bus: Bus,
        host: str = HOST,
        port: int = PORT,
        *,
        id: str = ID,
        connect: Connect | None = None,
        now: Now = time.monotonic,
        scripts: Scripts | None = None,
        journal: Journal | None = None,
        poll_s: float = POLL_S,
        cv_limit_s: float = CV_LIMIT_S,
        script_s: float = SCRIPT_S,
        first_backoff_s: float = FIRST_BACKOFF_S,
        max_backoff_s: float = MAX_BACKOFF_S,
    ) -> None:
        self._bus = bus
        self._id = id
        self._where = f"{host}:{port}"
        self._connect: Connect = connect or (
            lambda: asyncio.open_connection(host, port)
        )
        self._now = now
        self._scripts = scripts
        self._journal = journal
        self._script_s = script_s
        self._poll_s = poll_s
        self._cv_limit_s = cv_limit_s
        self._first_backoff_s = first_backoff_s
        self._max_backoff_s = max_backoff_s
        self._writer: asyncio.StreamWriter | None = None
        # By topic, in the order each was first heard.
        self._wanted: dict[str, Wanted] = {}
        # In the order commanded. Kept through an outage: the station resumes
        # each locomotive's speed after one.
        self._commanded: dict[str, None] = {}
        self._answered = False
        # Whether the station has answered about the stash on this connection.
        # It says what the firmware has, so a restart does not clear it.
        self._stashed = False
        # None where the station has not answered since the link was last down.
        self._last_heard: float | None = None
        self._tracks: dict[str, bool] = {}
        self._every: bool | None = None
        self._modes: dict[str, str] = {}
        self._limits: dict[str, int] = {}
        self._build = ""
        # The last `<p…>` line the journal kept about each district.
        self._kept_power: dict[str, Line] = {}
        self._tripped: set[str] = set()
        self._alerted: set[str] = set()
        self._paused = False
        # The last report of each thing, by row and address.
        self._reported: dict[tuple[str, str], object] = {}
        # The last text posted under each widget name.
        self._posted: dict[str, str] = {}
        # The last position a script reported for each point.
        self._positions: dict[str, str] = {}
        self._railroad = ""
        # None where no script is loaded. `_text` is the running script's,
        # `_refused` the last text that did not load and `_refusal` why.
        self._script: script.Script | None = None
        self._text: str | None = None
        self._refused: str | None = None
        self._refusal: str | None = None
        self._trouble: str | None = None
        self._changed = False
        # What was last published on each of the two rows.
        self._track: tuple[str, str | None] | None = None
        self._link: tuple[bool, str] | None = None
        # The last `<JC>` sent.
        self._clocked: bytes | None = None
        # Programming-track requests not yet sent: the station takes one
        # command at a time.
        self._cv_queue: deque[CvRequest] = deque()
        self._cv_sent: Sent | None = None
        # Never reset, so a late reply to an earlier command cannot carry the
        # number of a later one.
        self._cv_number = 0
        # The station's half of the link row, without the script's trouble.
        self._reached = (False, f"not connected to {self._where}")
        self._said_link()
        self._publish_track()
        bus.subscribe(WANTED, self._on_wanted)
        bus.subscribe(RAILROAD, self._on_railroad)
        bus.subscribe(ALIVE_CONFIRMED, self._on_alive)
        bus.subscribe(CLOCK, self._on_clock)
        bus.subscribe(CV_ASKED, self._on_cv_asked)

    # -- the bus: what the hardware should do --------------------------------

    def _on_alive(self, topic: str, payload: Payload) -> None:
        """Restart the station's host timeout."""
        self._send(commands.HOST_TIMEOUT)

    def _on_clock(self, topic: str, payload: Payload) -> None:
        """Send the fast clock where its minute or its rate moved."""
        said = clock(payload)
        if said is None:
            return
        built = commands.clock(*said)
        if built != self._clocked:
            self._clocked = built
            self._send(built)

    def _on_wanted(self, topic: str, payload: Payload) -> None:
        """Remember one desired value, and apply it where a connection is open.
        One that becomes no command is dropped and not remembered."""
        split = split_device(topic)
        if split is None:
            return
        row, address = split
        if not self._recognises(row, address):
            return
        default = _built(row, address, payload)
        if default is None:
            return
        wanted = Wanted(row, address, payload, default)
        self._wanted[topic] = wanted
        if self._writer is not None:
            self._act(wanted)

    def _on_cv_asked(self, topic: str, payload: Payload) -> None:
        """Answer, send or queue one CV request. A write on the main is
        answered as sent, because the station sends no reply to it."""
        request = cv_request(payload)
        if request is None:
            rid = readable_id(payload)
            if rid is not None:
                said: Payload = {"id": rid, "failed": "the request could not be read"}
                self._bus.publish(CV_ANSWERED, said)
            return
        command = None
        if request.track == MAIN:
            if request.value is None:
                self._cv_failed(request, "a CV cannot be read on the main")
                return
            if request.addr is None:
                self._cv_failed(request, "a write on the main needs an address")
                return
            command = commands.cv_write_main(request.addr, request.cv, request.value)
            if command is None:
                self._cv_failed(
                    request,
                    f"'{request.addr}' is no locomotive address: the station"
                    f" takes 1 to {commands.ADDRESS_MAX}",
                )
                return
        elif request.addr is not None:
            self._cv_failed(
                request, "a request on the programming track takes no address"
            )
            return
        if not self._answered:
            self._cv_failed(request, UNREACHABLE_REASON)
            return
        if command is not None:
            self._send(command)
            self._cv_answer(request, {"value": request.value})
            return
        self._cv_queue.append(request)
        self._cv_next()

    def _cv_next(self) -> None:
        """Send the first queued request, unless a command is outstanding."""
        while self._cv_sent is None and self._cv_queue:
            request = self._cv_queue.popleft()
            number = commands.cv_number_after(self._cv_number)
            if request.value is None:
                command = commands.cv_read(request.cv, number)
            else:
                command = commands.cv_write(request.cv, request.value, number)
            if command is None:
                self._cv_failed(request, "the station cannot take these numbers")
                continue
            self._cv_number = number
            self._send(command)
            self._cv_sent = Sent(request, number, self._now())

    def _cv_replied(self, told: replies.Programmed) -> None:
        """Answer the outstanding command where the reply carries its number
        and CV."""
        sent = self._cv_sent
        if sent is None or (told.number, told.cv) != (sent.number, sent.request.cv):
            return
        if 0 <= told.value <= commands.VALUE_MAX:
            self._cv_ended(sent, {"value": told.value})
        else:
            self._cv_ended(sent, {"failed": _cv_failure(sent.request, told.value)})

    def _cv_refused(self) -> None:
        """Fail the outstanding command. An `<X>` names no command and no
        client, so it may have been meant for another."""
        sent = self._cv_sent
        if sent is None:
            return
        self._cv_ended(sent, {"failed": "the station refused the command"})

    def _cv_overdue(self) -> None:
        sent = self._cv_sent
        if sent is None or self._now() - sent.at < self._cv_limit_s:
            return
        self._cv_ended(
            sent,
            {"failed": f"no reply from the station within {self._cv_limit_s:g} s"},
        )

    def _cv_ended(self, sent: Sent, said: Payload) -> None:
        self._cv_sent = None
        self._cv_answer(sent.request, said)
        self._cv_next()

    def _cv_lost(self) -> None:
        """Fail the outstanding command and every queued request, in order."""
        lost = [self._cv_sent.request] if self._cv_sent is not None else []
        lost.extend(self._cv_queue)
        self._cv_sent = None
        self._cv_queue.clear()
        for request in lost:
            self._cv_failed(request, "the station stopped answering or restarted")

    def _cv_failed(self, request: CvRequest, why: str) -> None:
        self._cv_answer(request, {"failed": why})

    def _cv_answer(self, request: CvRequest, said: Payload) -> None:
        self._bus.publish(CV_ANSWERED, {"id": request.id, "cv": request.cv, **said})

    def _recognises(self, row: str, address: str) -> bool:
        """Whether the address has the shape its row takes. One the station has
        no packet for is dropped in `_built`."""
        levels = address.split("/")
        if row == WANTED_TRACK:
            return True
        if row == WANTED_TRACTION:
            return len(levels) == 1 and bool(address)
        if row == WANTED_FUNCTION:
            return len(levels) == 2 and all(levels)
        if row in (WANTED_POINT, WANTED_SIGNAL):
            return bool(address)
        return False

    def _act(self, wanted: Wanted) -> None:
        """Run the script's handlers for one desired value, or send this app's
        own command where it has none. Power ON is refused with no script
        loaded."""
        row = SCRIPT_ROW[wanted.row]
        power = commanded_power(wanted.payload) if row == script.ROW_POWER else None
        if power == ON and self._script is None:
            _log.warning("power ON refused: %s", self._trouble or "no script")
            return
        if power == OFF:
            # A commanded OFF ends every trip.
            self._tripped.clear()
            self._alerted.clear()
        # Also where a handler sends the speed, so that `shutdown` stops it.
        if wanted.row == WANTED_TRACTION:
            self._commanded[wanted.address] = None
        # The power's topic has no address under it.
        address = wanted.address or None
        handlers = self._handlers(row, address)
        if not handlers:
            self._send(wanted.default)
            return
        self._ran(handlers, self._firing(row, address, wanted.default))

    def _handlers(self, row: str, address: str | None) -> list[script.Handler]:
        loaded = self._script
        return [] if loaded is None else loaded.handlers(row, address)

    def _firing(
        self,
        row: str,
        address: str | None,
        default: bytes | None,
        message: str | None = None,
    ) -> Event:
        return Event(
            row,
            address,
            sends=self._send,
            texts=self._text_posted,
            points=self._point_reported,
            default=default,
            wanted=self._wanted,
            reported=self._reported,
            message=message,
        )

    def _text_posted(self, name: str, value: str) -> None:
        """`Event.text`. A script's arguments can be of any type."""
        given, said = cast(object, name), cast(object, value)
        if not isinstance(given, str) or not given or any(c in given for c in "/+#"):
            raise ValueError(f"{given!r} is no widget name")
        if not isinstance(said, str):
            raise TypeError(f"a widget's text is a string, and {said!r} is not")
        if self._posted.get(given) == said:
            return
        self._posted[given] = said
        self._bus.publish_text(f"{TEXT}/{given}", said)

    def _point_reported(self, address: str, position: str) -> None:
        """`Event.point`. A script's arguments can be of any type."""
        given, said = cast(object, address), cast(object, position)
        if not isinstance(given, str) or not given or any(c in given for c in "/+#"):
            raise ValueError(f"{given!r} is no point address")
        if said not in (commands.CLOSED, commands.THROWN):
            raise ValueError(f"{said!r} is no position")
        if self._positions.get(given) == said:
            return
        self._positions[given] = said
        frame: Payload = {"addr": given, "position": said}
        self._bus.publish(device_topic(DEVICE_POINT, given), frame)

    def _ran(self, handlers: list[script.Handler], firing: Event) -> None:
        """Run the handlers of one event, and send the default where one
        raised."""
        raised = False
        for handler in handlers:
            try:
                handler(firing)
            except Exception:  # noqa: BLE001 - a handler is a person's Python
                raised = True
                _log.exception(
                    "the handler %s raised on %s",
                    getattr(handler, "__name__", handler),
                    firing.row,
                )
        if raised:
            firing.default()

    def _started(self) -> None:
        """Set the station up, on a connect and after it restarts. `start` runs
        before the replay, whose handlers may change what it set."""
        # First, so a station that restarts during the lines below still reads
        # as restarted.
        self._send(commands.MARK)
        handlers = self._handlers(script.START, None)
        if handlers:
            self._ran(handlers, self._firing(script.START, None, None))
        # After `start`, which sets what these two ask for.
        self._send(commands.MODES)
        self._send(commands.LIMITS)
        for wanted in self._applied():
            self._act(wanted)
        self._clocked = None
        self._on_clock(CLOCK, self._bus.last_values.get(CLOCK, {}))

    def _applied(self) -> list[Wanted]:
        """Every desired value but the power, in the order first heard. A
        connect leaves the power as the station has it (ADR-0013 d.6)."""
        return [w for w in self._wanted.values() if w.row != WANTED_TRACK]

    # -- the script: the railroad's own commands -----------------------------

    @property
    def railroad(self) -> str:
        """The railroad the bus names, empty where it names none."""
        return self._railroad

    @property
    def changed(self) -> bool:
        """Whether the script's text has changed, so that the process has to
        end."""
        return self._changed

    def _on_railroad(self, topic: str, payload: Payload) -> None:
        """Take the railroad's name. `following` asks for its script."""
        name = payload.get("name")
        if isinstance(name, str):
            self._railroad = name
        # A load clears the clock row; the next railroad's clock goes out.
        self._clocked = None

    def load(self, text: str | None) -> None:
        """Run `text` and hold the handlers it registers. None is a railroad
        with no script and loads an empty one, so power ON is allowed. A text
        that raises is logged and said on the link row, and leaves no script
        loaded."""
        if text is None:
            self._script, self._text, self._refused = script.Script(), None, None
            self._trouble = None
        else:
            try:
                loaded = script.load(text)
            except Exception as broken:  # noqa: BLE001 - so is loading one
                _log.exception("the script for '%s' does not load", self._railroad)
                self._script, self._refused = None, text
                self._trouble = self._refusal = (
                    f"the script for '{self._railroad}' does not load: {broken}"
                )
            else:
                self._script, self._text, self._refused = loaded, text, None
                self._trouble = None
        self._said_link()
        self._publish_track()

    def asks(self) -> bool:
        """Ask the store once for the current railroad's script, blocking, and
        say whether the process has to end. Call it before `run()`, so that the
        first connect replays through the script's handlers."""
        scripts = self._scripts
        if scripts is None:
            return False
        return self._took(_asked(scripts, self._railroad))

    async def following(self) -> None:
        """Ask the store every `script_s`, and return when the text has
        changed. Never returns where there is no store."""
        while True:
            await asyncio.sleep(self._script_s)
            scripts = self._scripts
            if scripts is None:
                continue
            # The answer is taken here and not on the worker thread, because the
            # bus belongs to the loop thread.
            said = await asyncio.to_thread(_asked, scripts, self._railroad)
            if self._took(said):
                return

    def _took(self, said: "Asked") -> bool:
        """Take the store's answer, and say whether the process has to end."""
        if said.away is not None:
            self._without(said.away)
            return False
        return self._read(said.text)

    def _read(self, text: str | None) -> bool:
        """Load a first script, or say that the text has changed and the
        process has to end."""
        if self._script is not None:
            if text == self._text:
                return False
            self._changed = True
            return True
        if text is not None and text == self._refused:
            if self._trouble != self._refusal:
                self._trouble = self._refusal
                self._said_link()
                self._publish_track()
            return False
        self.load(text)
        # The connection opened before the script loaded, so `start` has not
        # run.
        if text is not None and self._script is not None and self._writer is not None:
            self._started()
        return False

    def _without(self, why: str) -> None:
        """Say on the link row why there is no script. Once one is loaded, a
        store that does not answer changes nothing."""
        if self._script is not None:
            return
        trouble = f"no script: {why}"
        if trouble == self._trouble:
            return
        _log.warning("%s", trouble)
        self._trouble = trouble
        self._said_link()
        self._publish_track()

    # -- the link: what the hardware reports ---------------------------------

    async def run(self) -> None:
        """Keep a connection to the station, until cancelled."""
        backoff = self._first_backoff_s
        while True:
            try:
                reader, writer = await self._connect()
            except OSError as away:
                self._publish_link(False, f"connecting to {self._where}: {away}")
                self._publish_track()
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, self._max_backoff_s)
                continue
            spoke = await self._session(reader, writer)
            # The backoff goes on growing where the station was not answering,
            # so a port that accepts and drops is not retried in a hot loop.
            if spoke:
                backoff = self._first_backoff_s
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, self._max_backoff_s)

    async def shutdown(self) -> None:
        """Send zero to every locomotive this app has commanded, then the track
        off. Sends nothing where no connection is open."""
        # Zeros first: the station keeps a speed per locomotive and resumes it.
        for addr in self._commanded:
            self._send(commands.traction(addr, 0.0))
        self._send(commands.track(OFF))
        # A widget's text outlives the process, so the handlers get `unknown`
        # and can replace it.
        self._unread(self._districts_reported())
        writer = self._writer
        if writer is not None:
            with contextlib.suppress(OSError):
                await writer.drain()

    async def _session(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> bool:
        """Serve one connection until it closes. Says whether the station was
        answering when it closed."""
        self._writer = writer
        self._stashed = False
        self._started()
        polling = asyncio.create_task(self._poll())
        why = CLOSED
        try:
            await self._listen(reader)
        except asyncio.CancelledError:
            why = STOPPED
            raise
        finally:
            polling.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await polling
            self._writer = None
            spoke = self._answered
            self._forget()
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()
            self._publish_link(False, f"the link to {self._where} closed", why)
            self._publish_track()
        return spoke

    async def _listen(self, reader: asyncio.StreamReader) -> None:
        buffered = b""
        try:
            while True:
                arrived = await reader.read(READ_SIZE)
                if not arrived:
                    return
                buffered, whole = replies.messages(buffered, arrived)
                for message in whole:
                    self._heard(message)
        except (ConnectionError, OSError):
            return

    async def _poll(self) -> None:
        """Ask the station what it is doing, for as long as the connection
        lasts. Only questions go here: a command would be carried out once a
        second."""
        polls = 0
        while True:
            await asyncio.sleep(self._poll_s)
            self._lower_if_silent()
            self._cv_overdue()
            self._send(commands.STATUS)
            self._send(commands.STASH)
            polls += 1
            if polls == STASH_POLLS and not self._stashed:
                _log.warning(
                    "the station at %s has not answered %s in %d polls:"
                    " a restart will not be seen",
                    self._where,
                    commands.STASH.decode(),
                    STASH_POLLS,
                )

    def _lower_if_silent(self) -> None:
        """Lower the link where the station has gone silent. The connection
        stays open, and the next message raises the link again."""
        last = self._last_heard
        if last is None:
            return
        silent = self._now() - last
        if silent < MISSED_POLLS * self._poll_s:
            return
        self._forget()
        self._publish_link(
            False,
            f"the station at {self._where} has not answered for {silent:g}s",
            SILENT,
        )
        self._publish_track()

    def _heard(self, message: bytes) -> None:
        """Take one whole message. Any message raises the link, whether this
        app reads it or not."""
        told = replies.reply(message)
        if isinstance(told, replies.Stash):
            self._stashed = True
        # Every boot clears the stash, so the station has restarted.
        restarted = isinstance(told, replies.Stash) and not told.held
        if restarted:
            # Before `_forget`, which clears the build this line carries.
            self._journalled({"restart": True})
            _log.warning("the station restarted, so start runs again")
            self._forget()
        if isinstance(told, replies.Power):
            if told.track:
                self._tracks[told.track] = told.on
            else:
                # Sent only when every track is on, or none is.
                self._every = told.on
                self._tracks = {name: told.on for name in self._tracks}
            if told.on:
                # `1` is printed only for a district that is on, so it ends a
                # trip or an alert that got no `NORMAL`.
                if told.track:
                    self._tripped.discard(told.track)
                    self._alerted.discard(told.track)
                else:
                    self._tripped.clear()
                    self._alerted.clear()
        elif isinstance(told, replies.Diagnostic):
            self._diagnosed(told)
        elif isinstance(told, replies.Lock):
            self._paused = told.locked
        elif isinstance(told, replies.Mode):
            self._modes[told.track] = told.mode
        elif isinstance(told, replies.Limits):
            # One line carries every track, A first.
            self._limits = dict(zip(replies.TRACKS, told.milliamps, strict=False))
        elif isinstance(told, replies.Banner):
            self._build = told.build
        elif isinstance(told, replies.Programmed):
            self._cv_replied(told)
        elif isinstance(told, replies.Refused):
            self._cv_refused()
        self._answered = True
        self._last_heard = self._now()
        self._publish_link(True, f"connected to {self._where}")
        self._publish_track()
        self._journalled_said(message)
        self._reports(told)
        handlers = self._handlers(script.REPORTED_MESSAGE, None)
        if handlers:
            said = message.decode(errors="replace")
            self._ran(handlers, self._firing(script.REPORTED_MESSAGE, None, None, said))
        if restarted:
            self._started()

    def _diagnosed(self, told: replies.Diagnostic) -> None:
        """Take a trip, an alert or a return to normal. A retry changes
        nothing: the district stays tripped."""
        district = told.track
        if told.kind == replies.TRIP:
            self._tripped.add(district)
            self._alerted.discard(district)
        elif told.kind == replies.NORMAL:
            self._tripped.discard(district)
            self._alerted.discard(district)
        elif told.kind == replies.ALERT and district not in self._tripped:
            self._alerted.add(district)

    def _reports(self, told: replies.Told | None) -> None:
        """Run the script's handlers for each report this message changed."""
        if isinstance(told, replies.Power):
            self._reported_by(script.ROW_POWER, told.track, ON if told.on else OFF)
        elif isinstance(told, replies.Turnout):
            # Not published on `device/point`: the station fakes its answer to
            # a throw (ADR-0030).
            self._reported_by(
                script.ROW_POINT,
                told.point,
                commands.THROWN if told.thrown else commands.CLOSED,
            )
        # A trip, a mode and a limit each arrive on a line of their own, so
        # every district is compared after every message.
        named = set(self._tracks) | self._tripped | self._alerted
        for district in sorted(named | set(self._modes) | set(self._limits)):
            self._reported_by(script.DISTRICT, district, self._district(district))

    def _district(self, district: str) -> District:
        if district in self._tripped:
            state = TRIPPED
        elif district in self._alerted:
            state = ALERT
        elif district in self._tracks:
            state = ON if self._tracks[district] else OFF
        else:
            state = None
        return District(state, self._modes.get(district), self._limits.get(district))

    def _districts_reported(self) -> list[str]:
        return [address for row, address in self._reported if row == script.DISTRICT]

    def _unread(self, districts: list[str]) -> None:
        for district in districts:
            self._reported_by(script.DISTRICT, district, UNREAD)

    def _reported_by(self, row: str, address: str, value: object) -> None:
        """Hold one report, and run its handlers where it differs from the
        last."""
        if self._reported.get((row, address)) == value:
            return
        self._reported[(row, address)] = value
        event = REPORTED_EVENT[row]
        handlers = self._handlers(event, address)
        if handlers:
            self._ran(handlers, self._firing(event, address, None))

    def _forget(self) -> None:
        """Drop everything the station said, so that its next report counts as
        a change. Fails every CV request, and reports each district `unknown`,
        which runs handlers."""
        districts = self._districts_reported()
        self._answered = False
        self._last_heard = None
        self._tracks.clear()
        self._every = None
        self._tripped.clear()
        self._alerted.clear()
        self._paused = False
        self._reported.clear()
        self._modes.clear()
        self._limits = {}
        self._build = ""
        self._kept_power.clear()
        self._unread(districts)
        self._cv_lost()

    def _send(self, message: bytes) -> None:
        """Write one message, or drop it where no connection is open."""
        writer = self._writer
        if writer is not None:
            writer.write(message)

    # -- the bus: what the hardware is observed to do ------------------------

    def _observed(self) -> str:
        """The power the station reports: `on` where at least one district is
        powered and not tripped, `off` where it has said nothing. An emergency
        stop lock leaves the rails live, so it does not count here."""
        if not self._answered:
            return OFF
        named = set(self._tracks) | self._tripped | self._alerted
        if named:
            # A district near its limit is still powered.
            powered = any(
                district in self._alerted or self._tracks.get(district, False)
                for district in named - self._tripped
            )
        else:
            powered = self._every is True
        if not powered:
            return OFF
        return ON

    def _reason(self) -> str | None:
        """Why the supply reads as it does, or None where there is nothing to
        say."""
        if self._link is not None and not self._link[0]:
            return UNREACHABLE_REASON
        parts: list[str] = []
        if self._tripped:
            districts = sorted(self._tripped)
            named = "district" if len(districts) == 1 else "districts"
            parts.append(f"{named} {', '.join(districts)} tripped")
        if self._paused:
            parts.append("emergency stop locked at the station")
        return "; ".join(parts) or None

    def _publish_track(self) -> None:
        """Publish the supply where its word or its reason moved. Publish the
        link first: the reason is read off it."""
        said = (self._observed(), self._reason())
        if said == self._track:
            return
        self._track = said
        observed, why = said
        frame: Payload = {"power": observed}
        if why is not None:
            frame["reason"] = why
        self._bus.publish(DEVICE_TRACK, frame)

    def _publish_link(self, up: bool, detail: str, why: str | None = None) -> None:
        """Publish the link, and write to the journal and the log where the
        word moved. `why` is `STOPPED`, `CLOSED` or `SILENT`, on the way
        down."""
        if up != self._reached[0]:
            line: Line = {"link": UP if up else DOWN}
            if why is not None:
                line["why"] = why
            self._journalled(line)
            if up:
                _log.warning("the station answers, so start runs: %s", detail)
            else:
                _log.warning("the link is down: %s", detail)
        self._reached = (up, detail)
        self._said_link()

    def _said_link(self) -> None:
        """Publish the link row where its word or its detail moved. A script's
        trouble goes in the detail and leaves the word alone."""
        up, detail = self._reached
        if self._trouble is not None:
            detail = f"{detail}; {self._trouble}"
        said = (up, detail)
        if said == self._link:
            return
        self._link = said
        frame: Payload = {"id": self._id, "link": UP if up else DOWN, "detail": detail}
        self._bus.publish(device_topic(DEVICE_LINK, self._id), frame)

    # -- the journal: what the station said, kept ----------------------------

    def _journalled_said(self, message: bytes) -> None:
        """Write one message to the journal where it is of a kind that is kept.
        A `<p…>` is written only where its line, mode and limit included,
        differs from the last about that district."""
        kept = replies.kept(message)
        if kept is None:
            return
        line: Line = {"said": message.decode(errors="replace")}
        if kept.district:
            line["district"] = kept.district
            line["mode"] = self._modes.get(kept.district)
            line["limit"] = self._limits.get(kept.district)
        if kept.power:
            if line == self._kept_power.get(kept.district):
                return
            self._kept_power[kept.district] = line
        self._journalled(line)

    def _journalled(self, line: Line) -> None:
        """Write one line, with the railroad and the build, where there is a
        journal."""
        journal = self._journal
        if journal is None:
            return
        journal.wrote({"railroad": self._railroad, "build": self._build, **line})


def _asked(scripts: Scripts, railroad: str) -> Asked:
    """Ask the store for a railroad's script. Runs on a worker thread, so it
    must not touch `DccEx`."""
    if not railroad:
        return Asked(None, f"no railroad is named on {RAILROAD}")
    try:
        return Asked(scripts.text(railroad), None)
    except Unanswered as away:
        return Asked(None, str(away))


CV_READ_FAILED = {
    replies.NO_ACK: "no acknowledgement from the locomotive",
    replies.NO_CURRENT: "the programming track cannot measure current",
    replies.NO_TRACK: "the station has no programming track",
}

CV_WRITE_FAILED = (
    "the write was not acknowledged: no acknowledgement from the locomotive,"
    " no programming track, or a programming track that cannot measure current"
)
"""The station answers `-1` whatever the cause, so this names all three."""


def _cv_failure(request: CvRequest, value: int) -> str:
    if request.value is None and value in CV_READ_FAILED:
        return CV_READ_FAILED[value]
    if request.value is not None and value == replies.NO_ACK:
        return CV_WRITE_FAILED
    return f"the station answered {value}"


def _topic(row: str, address: str | None) -> str:
    """The topic of one desired value, from the script's word for its row."""
    topic = WANTED_BY_ROW[row]
    return f"{topic}/{address}" if address else topic


def _value(wanted: Wanted) -> object | None:
    """The value one desired frame states, as a script reads it."""
    row, payload = wanted.row, wanted.payload
    if row == WANTED_TRACTION:
        return desired_speed(payload)
    if row == WANTED_FUNCTION:
        return desired_function(payload)
    if row == WANTED_POINT:
        return desired_position(payload)
    if row == WANTED_SIGNAL:
        return desired_aspect(payload)
    return commanded_power(payload)


def _built(row: str, address: str, payload: Payload) -> bytes | None:
    """The command one desired value becomes, or None where the payload cannot
    be read or the station has no packet for it."""
    if row == WANTED_TRACTION:
        speed = desired_speed(payload)
        return None if speed is None else commands.traction(address, speed)
    if row == WANTED_FUNCTION:
        addr, number = address.split("/")
        value = desired_function(payload)
        return None if value is None else commands.function(addr, number, value)
    if row == WANTED_POINT:
        position = desired_position(payload)
        return None if position is None else commands.point(address, position)
    if row == WANTED_SIGNAL:
        aspect = desired_aspect(payload)
        return None if aspect is None else commands.signal(address, aspect)
    power = commanded_power(payload)
    return None if power is None else commands.track(power)
