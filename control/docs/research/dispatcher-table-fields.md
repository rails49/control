# The dispatcher's table: each field, its writers and readers, and what it serves

Research for [#2159](https://github.com/rails49/rails49/issues/2159),
questions 1 and 2 of
[#2157](https://github.com/rails49/rails49/issues/2157#issuecomment-7855637479).
Read at commit `c4446c91c`. Every path is under `control/`. `table.py`,
`dispatch.py` and `locking.py` are in `src/tc49/dispatcher/`; `following.py`
is `src/tc49/lib/following.py`.

## Summary

- `Table` has 14 state fields and `layout`, which is configuration and is
  left out of equality (`table.py:189`). The records it holds add 22 fields:
  `Active` 4, `Move` 4, `Following` 8 (4 of its own and 4 from `Seen`),
  `ByMove` 4, `Route` 2.
- Two top-level fields follow from the others: `block_of` and `joining`.
  Four follow in part: `locks`, `crossing`, `departure` and `residue`. The
  other eight hold facts that are recorded nowhere else.
- In the records, `Active.outstanding`, `Following.exit`, `.entry`, `.far`,
  `Following.head_in` and `ByMove.far` follow from other fields. `Move.locked`
  and the value of `joining` are written and never read after the grant.
- 11 rules end a lock. They all go through four places in `table.py`, plus
  the rebuild at a restart.
- No Python code outside `src/tc49/dispatcher/` reads a `Table` field. Other
  programs read the copies the dispatcher publishes on `state/allocation`.

## What "serves" means here

Each field is marked with what reads it for:

- **lock rules**: taking a lock (`Table.obstacle`, the strategies, `safe()`)
  or ending one (the rules in the last section);
- **restart**: what a restart keeps or rebuilds (`restored`,
  `dispatch.py:694`; `adopting`, `table.py:1309`);
- **disputes**: judging a reading (`_explained`, `table.py:804`) and
  `disputed_blocks` (`table.py:287`);
- **joins**: a join's last move and "joined";
- **without sensors**: running without sensors (#1314);
- **other**: signals, the drain (`Table.moving`), admission and the panel's
  picture.

## The fields of `Table`

### `locks` (`table.py:190`)

- Records: each locked block or transit, and the one train that holds it.
- Written by: `committing` (`table.py:1136`), `locking` (`:1173`), `granting`
  (`:1194`), `granting_last` (`:1231`), `adopting` (`:1327`), `placing`
  (`:994`-`996`), `passing` (`:1066`). Deleted by `releasing` (`:927`),
  `placing` (`:995`), `_open` (`:1427`) and `_give_up` (`:1620`).
- Read by: in `table.py`, `obstacle` (`:322`, `:330`, `:334`), `free`
  (`:399`), `standing_still` (`:422`), `kept` (`:473`), `locked_ahead`
  (`:528`-`529`), `broken` (`:564`-`628`), `releasing` (`:919`-`923`),
  `placing` (`:983`), `opening` (`:1103`), `setting_without_sensors`
  (`:1363`), `_spent` (`:1416`), `_entered_ahead` (`:1608`). In `locking.py`,
  `congested` (`:137`), `Incremental.grant` (`:381`), `reach_ahead` (`:404`),
  `state_view` (`:443`), `_unsafe_obstacle` (`:498`, `:509`). In
  `dispatch.py`, `allocation` (`:568`), `_take` (`:1733`), `_last_moves`
  (`:2700`), `_holds` (`:3008`), `_throw` (`:3074`).
- Follows from the others: in part. Three of the four kinds of lock are
  stated again elsewhere, and `broken` checks that they agree:
  - the standing lock is `block_of[train]` (`broken`, `:563`-`568`);
  - a lock on a train's `occupied` list is that train's (`:572`-`578`);
  - a residue resource is in `residue`, but its holder is only in `locks`.

  A lock held ahead is on no list (`table.py:212`-`213`). It is recorded only
  here, and so is the holder of residue.
- Serves: lock rules. Also signals (`locked_ahead` in `aspects`,
  `dispatch.py:503`-`509`), the points (`_throw`, `dispatch.py:3074`) and the
  picture.

### `block_of` (`table.py:191`)

- Records: the block each placed train is recorded in. Being a key is what
  makes a train placed (GLOSSARY.md, **Placed**). The train stays recorded in
  the block it left until its head is in the next (`table.py:199`-`200`).
- Written by: `placing` (`:997`), `removing` (`:1048`), `arriving` (`:1301`),
  `adopting` (`:1329`), `passing` (`:1067`), `_head_in` (`:1521`).
- Read by: `_tail_block` (`:358`), `broken` (`:561`), `_on` (`:953`),
  `withdrawing` (`:1275`), `cancelling` (`:1250`), `placing` (`:982`);
  `_parked` and `state_view` (`locking.py:152`, `:453`); `aspects`
  (`dispatch.py:514`), `allocation` (`:566`), admission (`:1142`),
  `_block_at_rest` (`:1399`), `_expected_block` (`:1451`), `_launch_to_come`
  (`:1471`), `_place` (`:1617`), `_grant` (`:2596`).
- Follows from the others: yes. The keys of `block_of` and `occupied` are the
  same: every write of one key set writes the other (`placing`
  `:997`-`998`, `removing` `:1048`-`1049`, `adopting` `:1329`-`1330`,
  `passing` `:1067`-`1068`). The value is the block nearest the head on the
  train's `occupied` list. A grant puts the transit at the head and leaves
  `block_of` alone (`:1202`). The head coming in puts the block at the head
  and records the train there (`:1520`-`1521`). A move back over a transit
  moves the transit to the head the same way (`_to_head`, `:1537`). The one
  exception is a run without sensors: the list holds the whole route
  (`committing_whole`, `:1157`-`1161`) and `block_of` stays at the route's
  first block, which is `active.route.blocks[0]`.
- Serves: lock rules (the standing lock; the idle obstacles in `state_view`),
  restart (adopted as `trains`, `dispatch.py:709`), admission and signals.

### `active` (`table.py:192`) and the record `Active` (`table.py:95`)

- Records: each train with a committed route (GLOSSARY.md, **Active / idle
  train**). Its fields:
  - `request_id` (`:98`): the request the dispatcher keeps;
  - `route` (`:99`): the route chosen, fixed from then on (ADR-0002);
  - `cur_index` (`:100`): the index of `cur(t)`, which moves one block on at
    the grant (`granting`, `:1199`), back at a withdrawal (`:1270`);
  - `outstanding` (`:101`): the granted move whose head is not yet in.
- Written by: `committing` (`:1138`), `granting` (`:1198`), `_head_in`
  (`:1518`), `withdrawing` (`:1269`). Removed by `retiring` (`:944`),
  `completing` (`:1285`), `arriving` (`:1302`), `setting_without_sensors`
  (`:1358`).
- Read by: in `table.py`, `free` (`:402`-`405`), `broken` (`:602`-`616`),
  `reading` (`:782`-`790`), `_held_for_a_reading` (`:874`), `_accounted`
  (`:888`-`890`), `arriving` (`:1297`), `_entered_ahead` (`:1600`-`1610`). In
  `locking.py`, `congested` (`:141`), `_standing_refusal` (`:223`), both
  `grant`s (`:295`, `:368`), `reach_ahead` (`:399`), `state_view`
  (`:439`-`451`), `_unsafe_obstacle` (`:501`). In `dispatch.py`, almost every
  request handler: `_started` (`:1087`), `_request` (`:1096`),
  `_cancel_request` (`:1813`-`1828`), `_arrive` (`:1886`), `_withdrawn`
  (`:2033`-`2049`), `_request_over` (`:2305`-`2311`), `_grant`
  (`:2557`-`2562`), `_last_moves` (`:2678`-`2687`), `_second_blocks`
  (`:2750`-`2757`), `_announce` (`:2903`-`2928`), `_locked` (`:2967`),
  `aspects` (`:495`-`510`), `allocation` (`:555`-`564`).
- Follows from the others:
  - `request_id` and `route`: no.
  - `cur_index`: no in general. For a route that comes to each block once it
    is the index of `block_of[train]` in `route.blocks`, plus one while a move
    is outstanding (`standing_index`, `dispatch.py:428`-`433`). A route with
    vias may repeat a block (SAFETY.md:161-165), and then the index is the
    only record of how far along the train is.
  - `outstanding`: yes. It is set where the train is put in `crossing`
    (`granting`, `:1199`-`1201`) and cleared where it is taken out
    (`_head_in`, `:1518`-`1519`; `withdrawing`, `:1270`-`1272`). `broken`
    checks `crossing[train] == outstanding.transit` (`:613`-`616`). Its
    `from_block`, `transit` and `into` are `route.blocks[cur_index - 1]`,
    `route.transits[cur_index - 1]` and `route.blocks[cur_index]`
    (`locking.py:303`-`307`, `:382`).
- Serves: lock rules (the route ahead in `safe()`; `_entered_ahead` in the
  whole-train-in rule), joins (a route of one block, `dispatch.py:2633`) and
  signals. Not kept across a restart (`dispatch.py:710`-`712`).

### `departure` (`table.py:196`)

- Records: the end a train leaves by once the last route committed for it is
  done.
- Written by: `committing` (`:1140`). Removed by `retiring` (`:946`) and
  `setting_without_sensors` (`:1358`). `completing` keeps it (`:1282`-`1286`).
- Read by: `dispatch.py` only, through `effective_departure`
  (`dispatch.py:398`-`419`), at admission (`:1474`) and launch (`:2598`).
- Follows from the others: while the train is active it is
  `departure_end(entered(route))` (`:1140`). Once the run completes, `active`
  loses the train and this is the only record of the end.
- Serves: other (admitting and launching a chained request). No lock rule
  reads it.

### `crossing` (`table.py:204`)

- Records: the transit a train is crossing, from the grant until its head is
  in. Kept across a restart as a placement hint with no route behind it
  (`:201`-`203`).
- Written by: `adopting` (`:1323`), `granting` (`:1201`), `granting_last`
  (`:1234`). Removed by `_head_in` (`:1519`), `withdrawing` (`:1272`),
  `retiring` (`:945`), `placing` (`:1000`), `removing` (`:1051`),
  `committing_whole` (`:1156`). `setting_without_sensors` keeps it
  (`:1344`).
- Read by: `moving` (`:461`-`465`), `_held_for_a_reading` (`:873`-`878`),
  `removing` (`:1032`), `broken` (`:607`, `:613`, `:617`); `aspects`
  (`dispatch.py:512`-`514`), `allocation` (`:567`), admission
  (`:1156`), `_block_at_rest` (`:1403`).
- Follows from the others: in part. For an ordinary move it is
  `active.outstanding.transit` (`broken`, `:613`-`616`). It is independent in
  two cases: a hint restored at a restart, and an entry a change of
  `without_sensors` left, neither with an active train behind it; and a
  join's last move, where the train has no outstanding move (`:1234`). The
  comment at `:197`-`198` says it is "exactly the trains with an outstanding
  move", which the join's last move contradicts.
- Serves: restart (the hint, `dispatch.py:777`-`781`), disputes (line 6 of
  `_explained`, `:822`-`825`), joins, other (`moving` and the drain;
  admission refuses a train listed crossing with no request, `dispatch.py:1164`).

### `readings` (`table.py:211`)

- Records: the level each sensor last settled at, for the sensors a row has
  spoken for. A missing key is not a clear reading.
- Written by: `reading` (`:777`-`778`). Empty at a restart; the retained rows
  fill it, and a sensor's first reading is judged by the wider rule
  (`:836`-`837`).
- Read by: `reading` (`:772`, the repeat check), `reads_occupied`
  (`:282`-`283`), `disputed_blocks` (`:299`), `standing_still` (`:416`),
  `_tail_block` (`:369`), `_explained` (`:836`), `granting` (`:1212`),
  `_head_in` (`:1531`).
- Follows from the others: no. It is input.
- Serves: lock rules (a block that reads occupied is not entered,
  `obstacle` `:321`; `exit_read` at the grant, `:1212`), disputes, residue
  (`kept`, `opening`).

### `occupied` (`table.py:216`)

- Records: for each placed train, the blocks and transits it occupies, tail
  to head. A lock on no list is held ahead (`:212`-`213`). It is GLOSSARY.md,
  **Occupied**: by the lock table, until the tail has been seen to leave.
- Written by: `placing` (`:998`), `removing` (`:1049`), `committing_whole`
  (`:1158`), `granting` (`:1202`), `granting_last` (`:1235`), `withdrawing`
  (`:1273`-`1276`), `cancelling` (`:1250`), `arriving` (`:1298`), `adopting`
  (`:1330`), `passing` (`:1068`), `_head_in` (`:1520`), `_give_up`
  (`:1618`).
- Read by: in `table.py`, `_tail_block` (`:357`), `kept` (`:480`),
  `locked_ahead` (`:523`), `broken` (`:572`, `:585`), `_on` (`:954`),
  `_explained` (`:840`), `_accounted` (`:887`), `_tail_out`
  (`:1557`-`1558`), `_tail_in` (`:1575`-`1580`), `_entered_ahead` (`:1604`).
  In `locking.py`, `_parked` (`:154`), `_increment_obstacle` (`:240`),
  `reach_ahead` (`:405`), `state_view` (`:455`, idle trains only). In
  `dispatch.py`, `allocation` (`:569`-`571`).
- Follows from the others: no.
- Serves: lock rules (what a reading releases; idle obstacles; a transit
  refused while the tail is on a conflicting one, `_tail_block`), restart
  (adopted and locked again, `adopting` `:1325`-`1331`), disputes (lines
  2 to 5 of `_explained`), without sensors (the whole route).

### `following` (`table.py:220`) and the record `Following` (`table.py:105`)

- Records: for each train, the moves whose readings are still expected,
  oldest first. A record outlives the request (`:106`-`107`). Its fields:
  - `move` (`:116`): the `Move` granted;
  - `exit`, `entry`, `far` (`:117`-`119`): `X.e`, `Y.f` and the end of `Y`
    opposite `f`;
  - from `Seen` (`following.py:43`-`47`): `exit_read`, `exit_clear`,
    `head_in`, `at_far`.
- Written by: `granting` adds one and drops every older record that reached
  its far sensor (`:1204`-`1214`). `_followed` replaces a record with what a
  reading made of it (`:1488`). Dropped by `_tail_out` (`:1561`), `_tail_in`
  (`:1591`), `granting_last` (`:1236`), `placing` (`:999`), `removing`
  (`:1050`), `withdrawing` (`:1277`), `setting_without_sensors` (`:1358`).
- Read by: `reading` (`:783`, `:792`-`794`), `_explained` (`:841`-`846`),
  `moving` (`:455`-`460`), `newest` (`:488`), `granting` (`:1205`-`1206`),
  `_followed` (`:1484`-`1487`), `_tail_out` (`:1555`-`1556`), `_tail_in`
  (`:1574`-`1576`), `_short_of_exit` and `_taken` (`:1440`, `:1456`-`1465`);
  `_cancel_request` (`dispatch.py:1839`-`1843`) and `_last_moves`
  (`:2680`, `:2688`).
- Follows from the others: the list does not. In a record:
  - `exit`, `entry`, `far` follow from `move.transit`, `move.into` and the
    layout (`granting`, `:1203`, `:1207`-`1213`).
  - `head_in` follows, in every path traced: it is false only on the newest
    record of an active train with an outstanding move. A grant needs no
    outstanding move (`dispatch.py:2560`), and the head coming in clears
    `outstanding` (`:1518`).
  - `exit_read`, `exit_clear` and `at_far` record readings and follow from
    nothing else.
- Serves: lock rules (it is the only way a reading releases a lock; see the
  last section), disputes (line 1 of `_explained`; out-of-order readings),
  other (`moving`; when a request ends, `MoveEnded`, `:1492`-`1499`). Not
  kept across a restart (`dispatch.py:713`-`714`).

### The record `Move` (`table.py:84`)

- Records: `from_block`, `transit`, `into`, and `locked`, what the grant
  newly locks (`:85`-`88`).
- Written by: the strategies (`locking.py:303`-`308`, `:382`).
- Read by: `granting` (`:1194`-`1196`) for `locked`; `withdrawing`
  (`:1274`), `_head_in` (`:1515`), `_tail_out` (`:1556`), `_tail_in`
  (`:1576`) and `dispatch.py` (`:1828`-`1835`, `:1841`, `:2040`-`2041`,
  `:2756`) for the other three.
- Follows from the others: `from_block`, `transit` and `into` follow from
  `route` and `cur_index` while the train is active. In `Following.move`,
  after the run ends, they are the only record. `locked` is read at the grant
  and never again; it rides along in `Active.outstanding` and
  `Following.move`.

### `residue` (`table.py:228`)

- Records: what a train taken off the layout still holds because a sensor
  last read occupied (ADR-0069): each such block, and each transit on its
  list while either of that transit's blocks is kept (`kept`, `:467`-`484`).
  The holder is in `locks`.
- Written by: `removing` adds (`:1047`). Removed by `placing` (`:988`),
  `passing` (`:1065`), `opening` (`:1104`), `_open` (`:1428`).
- Read by: `free` (`:400`), `standing_still` (`:422`), `broken`
  (`:570`, `:584`, `:588`-`601`), `releasing` (`:922`),
  `_held_for_a_reading` (`:871`), `opening` (`:1093`), `_spent`
  (`:1414`-`1418`), `setting_without_sensors` (`:1360`-`1367`), `placing`
  (`:991`); `_take` (`dispatch.py:1733`). `obstacle` gives holder `""` for
  the train's own residue through `holder == train` (`:324`), not by reading
  this field.
- Follows from the others: in part. While the holder is off the layout, it
  is the set of locks whose holder is not in `block_of` (`broken`,
  `:569`-`571`). A removed train placed again elsewhere keeps its residue:
  `releasing` skips residue (`:922`) and `placing` discards only the block
  placed into (`:988`). Then the holder is placed and only this field says
  the lock is residue. `Panel.free` (`ui/src/model/panel.ts:1808`-`1809`) assumes
  the first case: it treats a lock as residue only where its holder is not
  placed. In the second case the panel calls the block not free and
  `Table.free` calls it free.
- Serves: lock rules (it is an obstacle, `standing_still` `:422`; it ends by
  `opening`), disputes (line 6 of `_explained`). Not kept across a restart:
  `restored` leaves `locks` behind (`dispatch.py:710`) and a removed train is
  in no picture's `trains`. [#2157's comment on residue](https://github.com/rails49/rails49/issues/2157#issuecomment-7856375602)
  decided to drop it.

### `unknown_sensors` (`table.py:233`)

- Records: the sensors `layout` last listed as not reporting.
- Written by: `not_reporting` (`:902`). Seeded at a restart from the bus
  (`dispatch.py:1005`-`1009`).
- Read by: `out_of_use` (`:276`), `moving` (`:454`), `_explained` (`:836`),
  `_short_of_exit` (`:1440`), `_taken` (`:1464`).
- Follows from the others: no. It is input.
- Serves: lock rules (a block out of use is not entered, left or passed,
  `obstacle` `:321`; residue waits while a sensor is listed, `opening`
  `:1096`; the far sensor counts for the head where the entry sensor is
  unknown, `following.py:86`-`96`), disputes (the wider rule for a returning
  sensor), other (`moving`).

### `without_sensors` (`table.py:238`)

- Records: whether `layout` last said the railroad runs without sensors.
- Written by: `setting_without_sensors` (`:1353`).
- Read by: `out_of_use` (`:274`), `reads_occupied` (`:281`),
  `disputed_blocks` (`:295`), `_tail_block` (`:355`), `standing_still`
  (`:414`), `moving` (`:452`), `cancelling` (`:1248`); in `dispatch.py` at
  `:1139`, `:1157`, `:1821`, `:1890`, `:1893`, `:2478`, `:2556`, `:2626`,
  `:2636`, `:2659`, `:2782`, `:2800`.
- Follows from the others: no. It is input.
- Serves: without sensors. It turns off every reading-based rule.

### `unexplained` (`table.py:243`)

- Records: the sensors whose change to `occupied` no train explained when it
  came.
- Written by: `reading` (`:774`-`778`), `placing` (`:1003`-`1005`),
  `passing` (`:1069`-`1071`), `arriving` (`:1303`-`1305`). `removing` leaves
  it (`:1023`-`1025`).
- Read by: `disputed_blocks` (`:297`) and `reading` (`:781`).
- Follows from the others: no. It is a judgement made against the table as
  it stood when the reading came, which later fields do not keep.
- Serves: disputes. Through `disputed_blocks` it also serves the lock rules:
  a disputed block is not entered and not left (`locked_ahead` `:521`,
  `:532`; `locking.py:225`), and an active train standing in one is frozen in
  `safe()` (`locking.py:444`-`449`). Not kept across a restart (`:242`).

### `by_move` (`table.py:248`) and the record `ByMove` (`table.py:123`)

- Records: for each train, the blocks it occupies that a move brought it
  into. A block with no entry is one it was placed in. Its fields: `entry`,
  `far` (the move's sensors, which name the block), `tail_in` (`entry` read
  clear after the head came in), `far_read` (`far` read occupied as the head
  came in or since).
- Written by: `_head_in` adds (`:1522`-`1533`); `reading` sets `far_read`
  (`:795`-`800`); `_tail_in` sets `tail_in` (`:1583`-`1590`); `_give_up`
  drops the block given up (`:1621`-`1629`). Cleared by `placing` (`:1001`),
  `removing` (`:1052`), `setting_without_sensors` (`:1358`).
- Read by: `_explained` (`:849`-`864`) and `_short_of_exit`
  (`:1440`-`1443`).
- Follows from the others: `far` is `opposite_end(entry)` (`:1211`, `:1530`).
  `entry` (which end the train came in by), `tail_in` and `far_read` record
  history. `tail_in` is set at the same reading that drops the `Following`
  record (`:1583`-`1591`); records are also dropped without it (`:1206`,
  `:1561`), so it cannot be read off `following`.
- Serves: disputes (lines 3 to 5 of `_explained`; a withdrawal, `:781`-`790`).
  It also filters the lock rules: `_short_of_exit` makes an entry reading out
  of order, so it gives no fact and releases nothing (`following.py:86`-`89`).
  Not kept across a restart (`:247`).

### `joining` (`table.py:255`)

- Records: for each train on a join's last move, the held block, from the
  grant of that move until the request ends.
- Written by: `granting_last` (`:1237`). Removed by `retiring` (`:947`),
  `placing` (`:1002`), `removing` (`:1053`), `setting_without_sensors`
  (`:1358`).
- Read by: `moving` (`:464`), `broken` (`:607`); `aspects`
  (`dispatch.py:511`), `allocation` (`:564`), `_revoke` (`:1800`), `_arrive`
  (`:1890`), `_last_moves` (`:2684`). Every reader reads the keys. No code
  reads the value.
- Follows from the others: yes. An active train in `crossing` with no
  outstanding move is on a join's last move: no other transition leaves
  that combination (`broken`, `:607`-`608`). The held block is the block of
  the crossing transit other than `block_of[train]`. `_held_for_a_reading`
  already works it out that way (`:873`-`878`).
- Serves: joins; other (`moving`, the join's `caution` aspect).

## Fields that are not fields

`out_of_use`, `disputed_blocks`, `reads_occupied`, `standing_still` and
`moving` are computed from the fields above on each call (`table.py:265`-`465`).
`State` in `dispatch.py` holds what else the dispatcher reads beside the table
(`dispatch.py:280`-`331`: `roster`, `power`, `overdue`, `held`,
`short_blocks`, `set`, `requested`, `named_by_join`). That is question 3 of
#2157 and is not answered here.

## Readers outside `src/tc49/dispatcher/`

- Python: none. `tc49.bench` imports `Dispatcher` and the strategies only
  (`src/tc49/bench/runner.py:25`, `src/tc49/bench/speed_profiles.py:19`). The
  tests read the table through `Dispatcher.state`.
- Over the bus, `allocation` (`dispatch.py:528`-`609`) publishes `block_of` as
  `trains`, `crossing`, `locks` and `occupied`, each request's
  `active.route` and `standing`, and the keys of `joining` as
  `join_granted`. Readers: the panel (`ui/src/model/panel.ts:898`-`904`),
  `layout` (`trains` at `src/tc49/layout/interface.py:313`, `join_granted` at
  `:1482`-`1488`), the scheduler (`crossing`,
  `src/tc49/scheduler/scheduler.py:921`), `lib/invariants.py`
  (`:277`-`294`), and the dispatcher's own restart (`restored`,
  `dispatch.py:744`-`788`).
- `residue` is not published. The panel infers it (see `residue` above).

## Where the docs differ from the code

`docs/dispatcher/INTERNALS.md`:

1. The field list (`:40`-`67`) leaves out `joining` (`table.py:255`).
2. The transitions table (`:94`-`110`) leaves out `locking`
   (`table.py:1165`), `granting_last` (`:1218`) and `passing` (`:1057`).
3. It says `granting` takes "what it locks ahead" (`:103`). `granting` locks
   only `move.locked` (`table.py:1194`). The second block is locked by
   `locking`, from `_second_blocks` (`dispatch.py:2762`).
4. The list of what drops a `Following` record (`:84`-`86`) leaves out a
   join's last move (`granting_last`, `table.py:1236`).
5. It says `FullRoute.launch` "locks every block and transit of the route or
   returns `None`" and `grant` "walks the already-locked route with no check"
   (`:183`-`185`). `launch` returns `Refused` when a resource is held
   (`locking.py:287`-`289`) and `None` only when no route exists
   (`:272`-`273`). `grant` refuses a train in a block out of use or disputed
   and a move into a block that reads occupied (`:291`-`302`).
6. The protocol is written with `state: State` (`:160`-`162`). The code
   takes `ReadOnlyState` (`locking.py:107`-`124`).

`docs/dispatcher/SAFETY.md`:

1. It says a block that reads occupied "and nobody standing in it — unheld,
   or residue" is `still` (`:38`-`45`). `standing_still` takes a block that
   reads occupied and is not locked, or is residue (`table.py:422`). A block
   that reads occupied and is locked to a train that does not stand in it,
   held ahead or behind it on its list, is not `still`.
2. It freezes an active train standing in a block out of use (`:46`-`50`)
   and one a listed join names (`:301`-`303`). `state_view` also freezes one
   standing in a disputed block (`locking.py:444`-`449`, #1496).
3. It says a train that fits the block it enters "is wholly in it by the time
   it stops, so what is behind it is released" (`:61`-`64`), and that
   counting the origin of a mid-transit train as free is sound because "the
   release is guaranteed" (`:56`-`59`). `state_view` gives `safe()` only an
   active train's `cur` and the locks ahead of it (`locking.py:439`-`451`).
   It does not give the blocks behind it on its `occupied` list. For a train
   that does not fit the block, those stay locked after it stops (#2155;
   see the at-far drop below), and `safe()` counts them as free.

## The rules that end a lock

Four places in `table.py` delete a lock: `releasing` (`:927`), `placing`
(`:994`-`995`), `_open` (`:1426`-`1428`) and `_give_up` (`:1619`-`1620`). A
restart adds a fifth: the table starts empty (`dispatch.py:948`). The rules
that call them:

By a reading:

1. **Tail out.** The block a move left is released once its exit sensor has
   read occupied and then clear and the head is in, whichever comes last.
   `_tail_out` (`table.py:1545`-`1562`), on `Facts.tail_out`
   (`following.py:94`, `:101`), from `_followed` (`table.py:1494`).
2. **Whole train in.** The move's transit is released with everything behind
   it on the train's list, except a block ahead on its route whose transit in
   is locked to it. `_tail_in` (`table.py:1565`-`1592`) with `_entered_ahead`
   (`:1595`-`1610`), on `Facts.whole_in` (`following.py:104`).
3. **Residue reads clear.** A residue block is released once neither of its
   sensors reads occupied and neither is unknown, and a kept transit once
   neither of its blocks is residue. `opening` (`table.py:1078`-`1106`) with
   `_spent` (`:1409`-`1421`), asked after every changed reading and every
   change of `unknown_sensors` (`dispatch.py:2253`).

By the end of a request:

4. **A run ends without arriving.** Everything held ahead is released; what
   the train is on is kept. `retiring` (`table.py:931`-`948`) with `_on`
   (`:951`-`955`). Called from a cancel that takes effect at once
   (`cancelling`, `:1241`; `dispatch.py:1844`), from the end of the move a
   cancel waited for (`dispatch.py:2310`), from a withdrawn move of a
   cancelled request (`:2048`-`2052`), and before a placement or removal
   (`_cancel`, `:2131`).

By a person's gesture:

5. **Placement.** What the train occupied behind it and its old standing lock
   (`placing`, `table.py:984`-`986`, `:994`-`995`); its own residue transits
   left with no block (`:1007`); another train's residue in the block and that
   train's transits kept for it alone (`:989`-`993`).
6. **Removal.** Everything but `kept`, what reads occupied (`removing`,
   `table.py:1034`, `:1045`; `_remove`, `dispatch.py:1713`-`1718`).
7. **"Joined".** Everything the joining train holds (`retiring` with nothing
   kept, `dispatch.py:1940`), and a transit the joined train kept for the held
   block alone (`removing`, `table.py:1036`-`1044`).
8. **Split.** A transit the marked train kept for the passed block alone
   (`passing`, `table.py:1073`-`1074`).
9. **"Arrived" without sensors.** Everything but the route's last block
   (`arriving`, `table.py:1297`-`1299`).
10. **A change of `without_sensors`.** Each active train's locks held ahead
    (`setting_without_sensors`, `table.py:1355`-`1357`); turning on, every
    train's residue (`:1360`-`1368`).

By a restart:

11. **Restart.** The table is rebuilt from the picture: each train's
    `occupied` list is locked again and nothing else
    (`dispatch.py:944`-`973`, `table.py:1325`-`1331`). Locks held ahead,
    residue and the locks of trains the picture does not place are gone
    (`restored`, `dispatch.py:709`-`714`).

### The rules that end a `Following` record

A reading releases a lock only through a `Following` record (rules 1 and 2).
Eight places drop one:

- `granting` drops every older record that has reached its far sensor
  (`table.py:1206`);
- `_tail_out` drops an older move into the block left (`:1561`);
- `_tail_in` drops this move and every older one (`:1591`);
- `granting_last` (`:1236`), `placing` (`:999`), `removing` (`:1050`),
  `withdrawing` (`:1277`) and `setting_without_sensors` (`:1358`).

The first is the at-far drop in #2155. For a train longer than the block it
enters, the far sensor can read occupied while the tail is still on the exit
sensor of the block before. The next grant then drops that record, the exit
sensor's clear reading finds no record, and the block before stays locked
until rule 2 fires for a later move (`table.py:1580`-`1581`). The comment at
`:1189`-`1191` states the assumption: "what that one left on the list stays
until this move's tail is in".

## Counts

- State fields of `Table`: 14 (`locks`, `block_of`, `active`, `departure`,
  `crossing`, `readings`, `occupied`, `following`, `residue`,
  `unknown_sensors`, `without_sensors`, `unexplained`, `by_move`, `joining`).
  `layout` is configuration. The records add 22 fields.
  - Follow from other fields: `block_of`, `joining`.
  - Follow in part: `locks` (all but locks held ahead and residue holders),
    `crossing` (all but restored hints and a join's last move), `departure`
    (while the train is active), `residue` (while its holder is off the
    layout).
  - Independent: `active`, `readings`, `occupied`, `following`,
    `unknown_sensors`, `without_sensors`, `unexplained`, `by_move`.
- Rules that end a lock: 11.
  1. Tail out: `_tail_out`, `table.py:1545`.
  2. Whole train in: `_tail_in`, `table.py:1565`.
  3. Residue reads clear: `opening`, `table.py:1078`.
  4. A run ends without arriving: `retiring`, `table.py:931`.
  5. Placement: `placing`, `table.py:958`.
  6. Removal: `removing`, `table.py:1011`.
  7. "Joined": `_joined`, `dispatch.py:1940`, `:1946`.
  8. Split: `passing`, `table.py:1057`.
  9. "Arrived" without sensors: `arriving`, `table.py:1289`.
  10. A change of `without_sensors`: `setting_without_sensors`,
      `table.py:1335`.
  11. Restart: `adopting`, `table.py:1309`, on an empty table,
      `dispatch.py:948`.

  Three of them (1 to 3) end a lock on a reading. The other eight end one on
  a request ending, a gesture, a setting or a restart.
