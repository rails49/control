# What the table reads from the track description, what dispatch.py holds beside it, and what the layout program does

Research for [#2160](https://github.com/rails49/rails49/issues/2160),
question 3 of
[#2157](https://github.com/rails49/rails49/issues/2157). Read at commit
`c4446c91c`. Paths are relative to `control/`. Words follow
`control/GLOSSARY.md`; "residue" means what a removed train still holds
(`Table.residue`, ADR-0069), which the glossary names under **Free block**.

## 1. What `Table` reads from `Layout`

`Table` keeps the `Layout` in its `layout` field, left out of equality and
hashing (`src/tc49/dispatcher/table.py:187-189`). `Layout` is defined in
`src/tc49/lib/layout.py:59-77`. `table.py` imports from it `Layout`,
`block_of`, `departure_end`, `opposite_end` and `transit_ends`
(`table.py:27-33`).

`Table` and the transitions read four things from it:

1. The two ends of a transit, `layout.connections[c].transits[name]`
   (`lib/layout.py:54`).
   - `transit_blocks` turns them into the transit's two blocks
     (`table.py:137-145`). Its callers: `Table.kept` (`table.py:481`),
     `broken` (`table.py:599`), `removing` (`table.py:1042`), `_spent`
     (`table.py:1419`) and `_held_for_a_reading` (`table.py:875`).
   - `_tail_block` reads the ends directly (`table.py:366-369`).
   - `transit_ends` (`lib/layout.py:520-567`) reads them through `_ends`
     (`table.py:1114-1118`), called by `entered` (`table.py:1109-1111`) and
     `granting` (`table.py:1203`).
2. Whether two transits conflict, `layout.conflicts`
   (`lib/layout.py:204-214`), which reads each connection's `concurrent`
   pairs. Callers: `Table.obstacle` (`table.py:333-340`), `_tail_block`
   (`table.py:360-365`) and `broken` (`table.py:620-628`).
3. The block names, `layout.blocks` keys, only to tell a block from a
   transit: `broken` (`table.py:592`), `removing` (`table.py:1041`),
   `opening` (`table.py:1094`) and `_spent` (`table.py:1415`). Three other
   places tell a transit by the dot in its name instead: `obstacle`
   (`table.py:333`), `_tail_block` (`table.py:361`) and `broken`
   (`table.py:623`).
4. Which block ends a connection holds, `layout.end_connection`, read through
   `departure_end` and `connected_end` (`lib/layout.py:440-482`). Only
   `committing` uses it, to settle the end a train leaves by
   (`table.py:1139-1140`).

`block_of` and `opposite_end` only take a name apart and read no layout
(`lib/layout.py:422-437`).

`Table` does not read block lengths (the values of `layout.blocks`),
`terminal_blocks`, `points`, `signal_at`, `passing_speed`, `stopping_speed`
or `stop_position` (`lib/layout.py:62-77`). A `Route` is built by
`routing.candidates`, which reads the layout itself
(`src/tc49/dispatcher/routing.py:1-13`); the table only stores the route it is
handed (`table.py:62-80`).

## 2. What `dispatch.py` holds beside the table

### `State` (`src/tc49/dispatcher/dispatch.py:274-331`)

`State` holds the `Table` and passes every table question through to it
(`dispatch.py:333-395`). Beside it:

| Field | What it records | Written | Line |
|---|---|---|---|
| `layout` | the track description | constructor | `dispatch.py:280` |
| `roster` | train to length | constructor, `_learn`, `_split_off`, `_rejoined` | `dispatch.py:281-288`, `1663`, `1753`, `1987-1994` |
| `power` | `on`, `draining` or `off`, from `layout` | `_on_power` | `dispatch.py:290-303`, `2401` |
| `overdue` | trains `layout` stopped for not arriving | `_on_overdue` | `dispatch.py:304-307`, `2439` |
| `held` | trains a throttle holds, from `state/taken` | `_on_taken` | `dispatch.py:308-314`, `2509` |
| `short_blocks` | whether a route may use a block shorter than the train | `_on_settings` | `dispatch.py:315-319`, `2476` |
| `set` | transits whose points are set, from `state/set` | `_on_set` | `dispatch.py:320-323`, `2453` |
| `requested` | trains with any request | each grant pass | `dispatch.py:324-327`, `2582` |
| `named_by_join` | trains a listed join names | each grant pass | `dispatch.py:328-331`, `2551-2553` |

`power`, `overdue`, `held`, `short_blocks` and `set` are copies of rows
`layout` publishes. `requested` and `named_by_join` follow from the request
list and are rebuilt at each grant pass. Two other rows from `layout` live in
the table, not in `State`: `unknown_sensors` and `without_sensors`
(`table.py:229-238`).

### `Request` (`dispatch.py:193-245`)

Each request alive is a `Request`. The fields that bear on what a train holds:

- `cancelling`: the block the newest move enters, where the request was
  cancelled before that move ended. The release waits for the move
  (`dispatch.py:204-208`; written `1828`, `1841`).
- `asked_back`: the move the dispatcher asked `layout` to take back for an
  unexplained reading (`dispatch.py:227-230`; written `2045`, `2267`).
- `taken_back`: the transit of a move `layout` took back, until it is granted
  again, which sends its `align` again (`dispatch.py:231-233`; written `2054`,
  `2892`).
- `join` and `last`: the train a join names, and the join's last transit and
  held block, which the route in `Active` lacks (`dispatch.py:234-239`;
  `last` written `2781`). While the last move is granted, `last[1]` is the same
  block as `Table.joining[train]` (`table.py:251-255`, `1237`).

The rest are about the request list: `depart`, `arrivals`, `phase`, `vias`,
`refused`, `revoking`, `priority`, `after`, `cancel_reason`
(`dispatch.py:195-243`).

### `Dispatcher` instance state (`dispatch.py:870-1043`)

| Attribute | What it records | Line |
|---|---|---|
| `_split` | train to the block it is marked split in | `dispatch.py:967-968`; written `1645-1647`, `1734`, `1938` |
| `_waiting` | per train, each locked transit whose `align` waits | `dispatch.py:926-927`; written `2982-2984`, `2996-3004` |
| `_requests` | every request alive, in list order | `dispatch.py:976-979` |
| `_seen_ids` | every request id used this session | `dispatch.py:980`, `1119` |
| `_finished` | each ended request's train and onward end | `dispatch.py:981-985` |
| `_phases` | sweeps run, the admission stamp | `dispatch.py:983`, `2529` |
| `_priority` | train to roster priority | `dispatch.py:937-939` |
| `_carless` | trains with no cars | `dispatch.py:940-944` |
| `_adds` | split trains whose store add is still wanted | `dispatch.py:921-922` |
| `_facing` | last `state/facing` row, read only at "joined" | `dispatch.py:924-925` |
| `_unfit` | trains the last rebuild took off | `dispatch.py:1034-1035` |
| `_broken` | the table rules broken at the last check | `dispatch.py:1036-1039`, `2341` |
| `_drain_asked` | a drain asked and not yet answered | `dispatch.py:1040-1042` |
| `_ordering` | stamps of the state rows consumed | `dispatch.py:987-993` |
| `_aspects`, `_allocation`, `_disputed`, `_published_moving` | last value published, so only changes go out | `dispatch.py:984-986`, `1027` |

`_bus`, `_strategy`, `_whole`, `_reread`, `_add_train` and `_join` are
collaborators, not state (`dispatch.py:914-923`).

Of all this, four hold facts about what track a train holds or will be given:
`_split` (a block that passes instead of being released), `_waiting` (an
`align` held back for a lock already taken), `Request.cancelling` (a release
put off until a move ends) and `Request.last` (the held block a join enters).

## 3. What the dispatcher leaves to the `layout` program

`layout` is the layout interface, `src/tc49/layout/interface.py`, described
in `docs/layout/README.md` (`docs/SYSTEM.md:74-77`, `1647`). It reads no lock.
Of the dispatcher's rows it reads `state/aspects`, `state/moving`, and of
`state/allocation` only where trains stand at start and which joins' last
moves are granted (`docs/layout/README.md:42-43`; `interface.py:313-316`,
`1482-1489`). "A block reads nothing here … The dispatcher's lock table is
that record" (`docs/layout/README.md:1409-1414`).

What the dispatcher leaves to it:

- Sensors. `layout` settles each level (confirm time, clear hold) and
  publishes `state/settled/sensor/<block>.<end>`
  (`docs/layout/README.md:1400-1445`, `1463-1469`). The dispatcher reads
  only those settled rows (`dispatch.py:2179-2184`).
- Sensors not reporting. `layout` lists them on `state/unknown_sensors`
  (`docs/layout/README.md:1450-1461`), and stops a train both of whose
  sensors are listed (`docs/layout/README.md:1471-1492`). The table counts such
  a train as not moving (`table.py:426-465`).
- Points. `layout` writes the points each `align` carries, lets one `align`
  authorise one crossing, and lists a transit on `state/set` once each
  reported point agrees (`docs/layout/README.md:214-243`, `1362-1380`). The
  dispatcher grants a move only over a transit on `state/set`
  (`dispatch.py:2881-2886`, `2894`), and an aspect counts depth only through one
  (`table.py:530`).
- Whether a move is acted on. The near-end check, from `layout`'s own record
  of where each train stands; a move held for its `align`, for a facing, for a
  reversal, or kept while power is `off` (`docs/layout/README.md:245-288`,
  `672-733`; `interface.py:310-316`, `530-539`).
- The following of each move it acts on, for speed and stops. It keeps its
  own crossing record per entered block and reads it with
  `tc49.lib.following.follow`, the function the table uses
  (`docs/layout/README.md:734-745`; `interface.py:1756-1770`;
  `table.py:1456-1465`).
- Speed and stops: traction, momentum, far stop, centered stop, speed
  limits, and the stopping speed while the signal ahead shows `stop`
  (`docs/layout/README.md:290-670`; `interface.py:1546-1581`).
- Signals. `layout` maps each aspect to a signal address through `signal_at`
  (`interface.py:1572-1580`).
- The arrival allowance and `state/overdue` (`docs/layout/README.md:943-990`).
  The dispatcher reads `state/overdue` for `state/moving` alone
  (`dispatch.py:2427-2440`).
- Withdrawals. `layout` answers `withdraw_wanted` with `move_withdrawn` or
  not (`interface.py:541-560`). The dispatcher changes the table only on that
  answer (`dispatch.py:2007-2055`).
- Power. `layout` owns the switch and ends a drain when `state/moving` reads
  false (`interface.py:1583-1587`). The dispatcher only asks for a drain
  (`dispatch.py:2348-2371`).
- Throttles, functions, CVs and shunting (`docs/layout/README.md:1061-1360`).
  The dispatcher reads `state/taken` (`dispatch.py:2495-2510`).
- Settings. `layout` keeps `short_blocks` and `without_sensors` and states
  them on `state/settings` (`interface.py:308`; `dispatch.py:2456-2481`).
- A join's last move. A person drives it; `layout` writes no speed, runs no
  allowance and lets the entered block's sensors stop nothing
  (`docs/layout/README.md:1015-1041`).
- Placement and removal. `layout` writes `0.0` and forgets the train's moves
  (`docs/layout/README.md:992-1013`; `interface.py:1438-1465`).

## 4. Exceptions to the lock rules that another module or program must know

The plain rules, as `table.py` and the glossary state them: a lock has one
holder and is an obstacle to every other train (`table.py:303-344`); a train
holds its standing lock and what it occupies or holds ahead (GLOSSARY.md,
**Lock**); a move enters only track locked to its train; a lock is taken by a
grant or a placement and given up by a release, each on the ledger
(`lock_granted`, `lock_released`, `train_placed`); a placement goes only into
a free block (GLOSSARY.md, **Free block**).

An exception counts here where code outside `table.py` must know the case to
act right. Each entry gives the sites outside `table.py`, then the
`table.py` lines that hold the case.

1. A placement may take a block another train holds as residue (#2153).
   - UI: `Panel.free` treats a lock whose holder is not placed as residue
     and free (`ui/src/model/panel.ts:1797-1799`, `1808-1809`). It has to
     infer this, because `state/allocation` carries no residue
     (`dispatch.py:562-604`).
   - `table.py`: `Table.free` (`table.py:394-401`), `placing`
     (`table.py:988-993`).
2. A placement ignores the placed train's own locks and route, because the
   placement cancels its requests first (#1440, ADR-0049).
   - `dispatch.py`: `_place` judges the block (`dispatch.py:1613`) before it
     cancels (`dispatch.py:1618`).
   - UI: `Panel.free` (`panel.ts:1794-1797`, `1803-1806`, `1810-1811`).
   - `table.py`: `Table.free` (`table.py:389-393`, `402-406`).
3. A removal keeps what reads occupied, not what the train is on, so the
   cancel that comes before it must be told what to keep (ADR-0069).
   - `dispatch.py`: `_remove` passes `Table.kept` to `_cancel`
     (`dispatch.py:1713-1717`); `_joined` passes `kept | {held}`
     (`dispatch.py:1943-1945`).
   - `table.py`: `Table.kept` (`table.py:467-484`), `removing`
     (`table.py:1034-1047`).
4. A block its marked train gives up, or holds as residue, passes to a new
   train with no `lock_released` (GLOSSARY.md, **Split**).
   - `dispatch.py`: `_take` (`dispatch.py:1722-1740`, residue test at
     `1733`), `passed_on` (`dispatch.py:612-637`), `_remove`
     (`dispatch.py:1714-1716`).
   - `table.py`: `passing` (`table.py:1057-1075`), called only from
     `dispatch.py`.
5. A join's last move enters a block locked to another train, and no
   reading releases anything the joining train holds (#2130).
   - `dispatch.py`: `aspects` shows `caution` over a block not locked to the
     train (`dispatch.py:510-516`); `_last_moves` locks the transit alone
     (`dispatch.py:2696-2704`); `_revoke` refuses the cancel
     (`dispatch.py:1799-1801`); without sensors the launch locks the last
     transit and not the block (`dispatch.py:2782-2785`).
   - `layout`: a `move` with `join: true` gets no speed, no allowance and no
     stop from the entered block's sensors, until `state/allocation` lists no
     `join_granted` for the train (`docs/layout/README.md:1015-1041`;
     `interface.py:356-358`, `1482-1489`).
   - UI: "Joined" from `join_granted` (`panel.ts:1858-1864`;
     `ui/src/ui/requests-row.ts:148-151`; `ui/src/ui/tc-driving.ts:577-590`).
   - `table.py`: `granting_last` (`table.py:1218-1238`), `joining`
     (`table.py:251-255`), `_held_for_a_reading` (`table.py:873-878`),
     `moving` (`table.py:464`), `broken` (`table.py:607`).
6. At "joined" the held block passes from the train joined to the joining
   train with no release and no residue.
   - `dispatch.py`: `_joined` (`dispatch.py:1943-1948`).
   - `table.py`: `removing` with `given` (`table.py:1028-1044`), `placing`
     (`table.py:973-974`).
7. A lock a train holds from an earlier visit of its route is not held
   ahead, and a block locked without its transit is occupied, not held ahead
   (#1230).
   - `locking.py`: `_increment_obstacle`
     (`src/tc49/dispatcher/locking.py:237-249`), `reach_ahead`
     (`locking.py:404-407`).
   - UI: `Panel.ahead` (`panel.ts:1755-1757`, `1771-1777`).
   - `table.py`: `held_from_earlier` (`table.py:492-498`), `locked_ahead`
     (`table.py:513-517`, `533`), `_entered_ahead` (`table.py:1595-1610`).
8. A train may hold two conflicting transits of its own route. The `align`
   for the later one waits until the train releases the earlier (#1430).
   `broken` checks conflicts only between different trains
   (`table.py:627`).
   - `dispatch.py`: `_locked` and `_unheld` (`dispatch.py:2954-3004`), the
     `_waiting` map (`dispatch.py:926-927`).
9. A move granted again after `layout` took it back takes no new lock, so
   no `align` follows a lock; the dispatcher sends it itself (#1499).
   - `dispatch.py`: `taken_back` (`dispatch.py:2054`, `2888-2892`).
   - `table.py`: `withdrawing` keeps the locks (`table.py:1262-1264`).
10. The grants a restart publishes are what each train occupies, not what it
    holds ahead.
    - UI: a `lock_granted` before the first picture sets standing and
      occupied (`panel.ts:819-825`).
    - `table.py`: `adopting` (`table.py:1325-1331`).
11. A placement moves a standing lock with `train_placed` and no
    `lock_granted` (`table.py:682-690`).
    - UI: `train_placed` sets the train's occupied list
      (`panel.ts:1186-1193`); the locks follow at the next picture.
12. Without sensors, a launch makes the whole route occupied, and a person's
    "arrived", cancel or placement ends the locks, not readings (#1314).
    - `dispatch.py`: `_launch` (`dispatch.py:2800-2809`), `_arrive`
      (`dispatch.py:1861-1902`, announced as `train_placed` at `1900`),
      `_cancel_request` (`dispatch.py:1821`), no moves granted
      (`dispatch.py:2556`).
    - UI: "arrived" offered only without sensors
      (`ui/src/model/run.ts:108`; `requests-row.ts:151`).
    - `table.py`: `committing_whole` (`table.py:1144-1162`), `arriving`
      (`table.py:1289-1306`), `cancelling` (`table.py:1241-1252`).
13. A cancel while the newest move has not ended keeps everything until that
    move ends (ADR-0049, #1171).
    - `dispatch.py`: `_cancel_request` (`dispatch.py:1821-1844`),
      `_request_over` (`dispatch.py:2296-2315`).

Not counted, each with the reason:

- Out of use and disputed blocks (`table.py:265-301`; `locking.py:219-227`,
  `444-449`). They stop grants and change no holder.
- An idle train holding its occupied list (`locking.py:453-457`). It is the
  rule itself (`table.py:546-548`).
- A restored crossing (`table.py:197-204`). It changes which readings are
  explained and `moving`, both inside `table.py`.
- The tail-block refusal (#1504, `table.py:346-371`), the train's own residue
  refused with no holder (`table.py:321-329`), and residue counted as an
  obstacle for `safe()` (`table.py:408-424`). All inside `table.py`;
  `locking.py` reads `standing_still` with no case of its own
  (`locking.py:459`) and never reads `residue` (`locking.py:74` is the only
  mention).
- A hand's throw of a point, refused on locked or committed transits
  (`dispatch.py:3074-3077`). No special case.

Count: 13 exceptions, known at 18 sites outside `table.py`. By exception:
1 UI; 2 `dispatch.py`, UI; 3 `dispatch.py`; 4 `dispatch.py`; 5 `dispatch.py`,
`layout`, UI; 6 `dispatch.py`; 7 `locking.py`, UI; 8 `dispatch.py`;
9 `dispatch.py`; 10 UI; 11 UI; 12 `dispatch.py`, UI; 13 `dispatch.py`.
By knower: `dispatch.py` 9, UI 7, `locking.py` 1, `layout` 1.

The ticket's two known ones, `Table.free` and `Panel.free`, are two sites of
exception 1; `Table.free` is inside `table.py`. Residue is in exceptions 1, 3
and 4. With residue dropped (the map's decision on question 7), 1 and 3 go and
4 loses its residue case, which leaves 11 exceptions at 16 sites.
