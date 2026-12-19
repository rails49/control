# How railway interlockings and model railroad dispatchers release track behind a train

Research note of 2026-12-19, for
[#2161](https://github.com/rails49/rails49/issues/2161), question 9 of
[#2157](https://github.com/rails49/rails49/issues/2157). Nothing here is
decided. Anything not confirmed from a source is marked "unconfirmed".

Words. "Section" is the interlocking sources' word for a stretch of track with
one detector. A rails49 block or transit plays the same part in the
comparisons. A sensor is a point near a block end, and a reading says what is
at the point, not what is in the block (`control/GLOSSARY.md:813`). Where a
source says a section or block "reads occupied", its detector reports
occupied. A rails49 block or transit reads nothing.

[`deadlock-avoidance-survey.md`](deadlock-avoidance-survey.md) section 6 says
that sectional release is the release-behind-the-train rule rails49 already
has. This note does not repeat it. It adds what that section leaves out: what
detector each release rule needs, and what each rule does when a case is
missed.

## Summary

- Every source releases in the order the train passed. The interlockings and
  JMRI read a detector that covers the whole section. Rocrail reads a point
  and checks that the train fits the block. None releases on a reading at one
  point with no use of the length of the train.
- Interlockings release each section when its detector, which covers the whole
  section, reports clear after the train occupied it. The sections are
  chained so that a section does not release before the one behind it. A
  section must be longer than the longest gap between two axles of a train.
- JMRI Dispatcher releases a section when its block occupancy sensors read
  unoccupied after the train entered it, oldest section first. It needs a
  detector that covers each block. For a train that is not fully detected it
  adds a rule on the length of the train.
- Rocrail works from point sensors. It frees the previous block when the train
  reaches the `in` sensor of the next block, and it checks that the train fits
  the block. Trains longer than a block are a separate mode that releases by
  length.
- Every source leaves track locked when a reading does not come, and a person
  ends the lock. Each source has about four ways to end a hold, and one is a
  person's.
- Option 8 has the shape of sectional release with sequence locking. It
  differs in one thing that matters: its clear reading is taken at one point,
  where an interlocking's is taken over the whole section.

## 1. Railway interlockings

### What ends a route lock

Pachl, section 3.1.3 "Locking and releasing Routes" (pages 46 and 47) [1]:

- Route locking keeps all route sections locked "until the train has cleared
  them or has come to a safe stop" (p. 46).
- The normal release is automatic "after the train has cleared the points". It
  is either a complete release or a sectional release (p. 46).
- Complete release: "the train must have cleared the entire point zone and
  must have occupied the destination track" (p. 46).
- Sectional release: "requires track elements that may release separately to
  have separate sections for track clear detection" (p. 46).
- Sequence locking: separately releasing elements "are connected by a
  so-called sequence locking. This prevents the release of a track element
  until the previous element has released" (p. 46).
- Overlaps: points in an overlap "are equipped with time release" and release
  "with a defined delay after the train has occupied the last track section"
  (p. 46).
- Cancelling a route with no train passed, and an emergency release when the
  normal release failed, are done by a person. Both are protected by time
  locking or by a command procedure with automatic recording (p. 47). Most
  railways delay the emergency release by time locking (p. 61).

US rules say the same. 49 CFR 236.767 defines route locking and adds that "as
a train clears a track section of the route, the locking affecting that
section is released" [2]. Route locking is required where switches are
power-operated and takes effect when the first pair of wheels passes a point
not more than 13 feet before the signal (236.408) [2]. Approach locking
(236.760) and time locking (236.768) are defined as separate locks that hold
for a set time after a signal is put back to its most restrictive aspect [2].

Sequential release, a feature of newer interlockings, lets a second route be
set while the first train is still on its route: in one model "the second
route is set when the train T2 is on the track-circuit T_01AC and when the
track-circuit T_02BC is free" (Limbrée et al., section 3.5, page 8) [4].

A published interlocking table for a station shows the release condition as
data. Route 3-3(3) "will be released when the track circuits 3-3T, 3-71AT,
3-71BT, 3-71CT, 101AT are clear; the track circuit 18T is occupied and then
clear; and the track circuit 63T is occupied" (Vanit-Anunchai, section 2.2,
page 20) [3]. A clear reading alone is not enough for 18T. It must follow an
occupied reading.

Rules that end a hold, as stated by Pachl: four. Two are automatic (complete
or sectional release, and the time release of an overlap). Two are by a
person (cancellation and emergency release). Approach locking is a condition
on cancellation, not an ending of its own [1, 3].

### Which reading releases a section

With track circuits. A track circuit reads the whole section between its
insulated joints. A vehicle's axles short the rails and the section reads
occupied. The circuit is closed, so a broken circuit also reads occupied and
the failure is safe (Pachl p. 10) [1]. A published station table notes that a
failed circuit "is occupied even if there is no train" (Vanit-Anunchai, note
1, page 19) [3].

With axle counters. Counting points at the section boundary count axles in and
out. The section is occupied until the counts are equal ("the parity of
numbers is necessary", Pachl p. 12) [1]. The section length is not limited and
rust, dirt and non-shunting vehicles do not matter (Pachl p. 12 to 13) [1].

Both need a detector that covers the whole section. A track circuit covers it
by wiring along the rails. An axle counter covers it by counting at both ends.
Neither is a point reading. A single counting point with no count would not
give an axle counter's answer: the count at the other end is part of it
(inference from [1]).

### A train longer than a section

The sources do not describe this as a special case. It follows from the rule.
Each section reads occupied while any axle is in it, so a long train holds every
section it covers, and each section releases when its own detector reads clear.

The one design rule the sources give is on short sections. Sections that
release separately "must have a minimum length that exceeds the maximum
possible distance between two axles in the train consist", so that a section
cannot read clear between two axles before the train has passed (Pachl p. 46)
[1]. A point sensor is a section of no length in this sense. It reads clear
between two cars wherever a gap exists. This is an inference from [1], not a
statement in it.

Pachl also notes that track clear detection is how many railways check that a
train is complete, because there is no usable on-board check for freight
trains (pp. 19 and 30) [1]. The passage of the train's rear is judged by the
detector reading clear.

### A reversal

Not found. The open sources describe release by the passage of the train in
one direction. A route that a train cannot or does not complete is cancelled
or emergency released by a person (Pachl p. 47, p. 61) [1]. Whether an
interlocking has an automatic release for a train that turns round inside a
route is unconfirmed. The standards that would say, such as RSSB GKRT0063
"Approach Locking and Train Operated Route Release", are sold or not readable
here; only their catalogue entries were seen [10].

### An occupancy the train did not make

- A section that reads occupied is not released. This holds for lost
  equipment, a forgotten train, a failed track circuit and a stuck axle
  counter alike (Pachl pp. 37 to 38, 41) [1].
- In an automatic block system the occupation must not vanish before the train
  has left: "If the occupation of the block section disappeared due to a
  malfunction of the track circuit while the train has not yet left the section
  (e.g., if some dirt has gotten on the rails), the block section will not
  release". With axle counters this is enforced because "the track occupation
  could never disappear without having the train passed through the counting
  point" (Pachl pp. 37 to 38) [1].
- To release a block section the train must also have restored the next signal.
  This "confirms that the train has safely passed the exit side" (Pachl p. 37)
  [1].
- An axle counter that lost count stays occupied until a person resets it. A
  conditional reset is allowed "only if the last count was in the outward
  direction"; an unconditional reset is allowed whatever the last count [5].
  Pachl warns that a reset with a forgotten train in the section is a hazard.
  If a second train with the same number of axles is counted in and the first
  train then counts out, "the section would clear while still occupied by the
  second train" (Pachl p. 41) [1].
- Sequence locking is what keeps a reading made by something other than the
  train from releasing a section ahead of its turn: a section does not release
  until the one behind it has (Pachl p. 46) [1]. No source says the
  interlocking decides which train made a reading.

### A missed case

The release does not happen and the route stays locked. A person ends it with
the cancellation or the emergency release, which most railways delay by time
locking (Pachl pp. 47 and 61). In the published station table the delay is 4
minutes (Vanit-Anunchai, section 2.2, page 21) [1, 3]. No source shows a
missed case freeing track.

## 2. Model railroad dispatchers

### JMRI Dispatcher

Read at JMRI commit `4b6929e8defd9920c3e6ad56006d85279c41d547` (the head of
`JMRI/JMRI` on 2026-12-19) [6], and the Dispatcher help pages [7]. File names
below are under `java/src/jmri/jmrit/dispatcher/` unless a path is given.

What the Dispatcher holds. It allocates Sections (one or more Blocks) to an
Active Train and keeps them in the order they were allocated. A Section's
occupancy is occupied when any of its Blocks reads occupied, and each Block
has an occupancy sensor (`java/src/jmri/implementation/DefaultSection.java:221`
to `:238`, `:562` to `:571`; Blocks help [7]).

What a sensor is assumed to report. A Block's sensor reports the whole Block.
The help says "Auto Allocate and Auto Release require reliable block
occupancy hardware", and that without resistance wheels on every car "the
virtual engineer has no way of knowing when the last car has exited a Block"
[7]. Stop sensors are point sensors, but they are used to stop a train, not to
release a Section [7].

The automatic release rule is `DispatcherFrame.checkAutoRelease()`
(`DispatcherFrame.java:3084`). A Section is released when all of these hold:

1. Its Use Status is Exited and its occupancy is not occupied (`:3111`).
2. It is the train's oldest allocated Section (`:3114`).
3. The train has at least one Section that reads occupied (`:3118`).
4. It is not the train's only allocated Section (`:3126`).
5. The next Section is allocated to the same train and has been entered
   (`:3152`).
6. The train is not WORKING, STOPPED, READY or in manual mode, unless the
   train has reached its restart point (`:3140` to `:3150`).
7. For a train set to Head Only, the length rule below holds (`:3156`).

Entered and Exited are set in `AllocatedSection.handleSectionChange`: an
occupied reading sets Entered and a later unoccupied reading sets Exited
(`AllocatedSection.java:301` to `:316`). The code does not check which train
made the reading. Any occupancy of the Section sets Entered.

Train length. An Active Train has a Train Detection setting. The field starts
as Head Only (`ActiveTrain.java:279`); the other settings are Head and Tail
and Entire Train (`ActiveTrain.java:227` to `:229`). The help says for Head and
Tail: "Sections will only be reused after the tail has passed". For Head Only
it adds that a Section "or any part of the section may not be reused if
occupied" [7]. For Head Only the code releases a Section only when the Sections
the train has exited, in front of the one being released, add up to at least
the train's Max Train Length (`DispatcherFrame.java:3241` to `:3279`). With no
length set the Section is kept and a warning is logged (`:3243`). The help
says the maximum length "is used during stopping and releasing sections" [7].

A train longer than a Section needs no special case in the rule: the Sections
it covers read occupied. The length rule covers the case where the detector
does not see the middle or the tail.

A reversal. The Reverse at End option flips the direction state of the
Sections still allocated and leaves their order alone
(`ActiveTrain.java:1630` to `:1660`; `AllocatedSection.java:495` to `:504`;
`AutoActiveTrain.java:2706`).
The release order stays the order of allocation. Whether a train that reverses
partway through its transit is handled is unconfirmed; the help describes the
option only for the end of a Transit [7].

An occupancy the train did not make. Auto Allocate "will never allocate an
OCCUPIED Section" [7]. Auto Release will not release an occupied Section.
A stray occupancy in an allocated Section sets Entered and Exited as a train
would (`AllocatedSection.java:313` to `:316`). The Dispatcher does not tell
the two apart. That is a reading of the code and is not stated in the help.

Rules that end a hold: four.

1. Auto Release, the rule above (`:3084`).
2. The Release button, which is refused when the Section is occupied and
   allowed only for the oldest Section after it is exited, and for the
   furthest Section before it is entered (`:948` to `:971`) [7].
3. Terminating the train, which releases everything "regardless of
   occupancy" (`:1986` to `:1995`) [7].
4. Scripts, which "is not restricted" [7].

A missed case. A Section that never reads occupied never becomes Exited and
is never released automatically. The Release button is refused when the
train has no occupied Section (`:3305`). Terminating the train frees it. So a
missed case leaves track allocated until a person ends it.

### Rocrail

Read from the Rocrail wiki [8]. The Rocrail source code was not read: the
repository host refused automated access. Unconfirmed against the code.

What a sensor is assumed to report. A block has one to five sensors with
events `enter`, `in`, `exit`, `pre2in`, `free`, `occupied` and others
(blocks "Routes" page, "Event") [8]. The sensors page says some sensor types
"can not 'see' whole sections of track and detect only changes" and others,
contact tracks and current sensors, can serve as a track occupancy detector
for the whole section [8]. So Rocrail takes both point sensors and section
detectors. The sensors page is dated 2010-03-12 on the page itself.

The release rule. "In automatic mode the starting block of a locomotive is
not freed until Rocrail has received the in-event of the destination block"
(sensors page) [8]. The `in` sensor is the second sensor of a block, where the train is brought
to a halt. Unless the train fits in the destination block, the rule frees the
previous block while the train's tail may still be in it (an inference).
Rocrail checks fit when it selects a route: the train fits if "the Train Length plus the
Min. block - train length is smaller or equal to the Block Length" (block
"General" page, Length) [8].

The previous block is also kept while any of its sensors reads active: "If a
locomotive leaves block A and triggers the in-event in block B block A is not
freed if one or more sensors are active", which is used to find lost cars
(sensors page) [8]. This is a reading of a point that withholds a release.

Train length. Other rules depend on it:

- "Free previous block on enter" frees the previous block, and optionally the
  route, on the `enter` or `free` event. It is for very short trains. The
  train must be shorter than the distance between a switch tongue and the
  sensor and than the gap between the sensors of two blocks. The block option
  Max. Length limits it to trains up to that length. A wrong length gives a
  ghost warning, and with the route option "turnouts that have not yet been
  cleared are modified by another route: Risk of derailment" (loc "Details"
  and block "General" pages) [8].
- Overlength trains may occupy several blocks and routes. "Blocks and routes
  are released gradually while running, as soon as they are no longer
  required for the configured train length" (Overlength page) [8]. The lengths
  of blocks, routes, locomotives and cars must be defined.

A reversal. Not found in the wiki pages read. Unconfirmed.

An occupancy the train did not make. A block that reads occupied with no
locomotive assigned raises a Ghost event. With "accept ghost" off the default
action is to switch off automatic mode and, by option, cut power or send an
emergency brake (block "General" page and the Rocrail Properties "Automatic" page) [8]. The ghost state
ends when the block is no longer occupied, or when a person resets it
("Reset Loc Assignment") [8]. Rocrail attributes a reading to a locomotive,
and treats one that it cannot as an alarm.

Rules that end a hold, from the pages read: at least four. The `in` event of
the next block, the early free on `enter` or `free`, the gradual release of an
overlength train, and a person's reset. The list is from the wiki and may not
be complete.

A missed case. A block is not freed without its event. The wiki shows no
timeout. Unconfirmed against the code.

### TrainController

Only one short source: a note in the TC-Wiki by a user (Silvio Richter,
November 2019, in German; the translation is mine) [9]. The vendor's manual
was not read.

"A previous section (block or turnout route) is released only when
TrainController can be sure that the train has entered the current block
completely and so left the previous section." It names two release options.
"Belegtmelder/intelligent" is for layouts where the track and every vehicle
trigger the occupancy detectors. "Nach vollständiger Einfahrt" (after the
whole train has entered) is for layouts where the cars trigger none [9]. The
note lists three cases: whether turnout fields are monitored by occupancy
detectors, whether cars trigger detectors, and whether only locomotives or
also cars are set up with lengths in the software. It recommends occupancy
detection on all track and all vehicles. When the track, the cars and the
software all meet that, TrainController sees from the detectors when a
section was left. When cars trigger nothing, the whole train must have entered
the next block [9].

So the source shows the same split as JMRI: a release on a detector that
covers the track, or a release when the whole train has entered the next
block. The behaviour of a missed case is unconfirmed.

## 3. Comparison

| Source | Detector the release rule needs | Length of train | Hold ends by | A missed case |
|---|---|---|---|---|
| Interlocking, track circuit | Whole section, wired along the rails | Sections longer than the longest axle gap | 2 automatic, 2 by a person | Stays locked; a person ends it after a delay |
| Interlocking, axle counter | Whole section, a counter at each end | None needed | Same | Stays occupied until a reset, with conditions |
| JMRI Dispatcher | Whole block, occupancy sensor and resistance wheels on every car | Max Train Length for Head Only | 4 | Stays allocated; a person ends it |
| Rocrail | Point sensors in the block (one to five); the block must fit the train | Block fit check; length limits on early release and overlength | 4 or more | Stays locked (not confirmed in code) |
| TrainController | Either, by option | Used for the second option | 2 options seen | Unconfirmed |

None of these sources frees track on a reading that did not come. The error
every one of them allows is to hold too long.

## 4. How close option 8 is

Option 8 of #2157: readings act on the list of what the train occupies, tail
to head. "When the sensor at the rearmost boundary of the list reads clear,
after this train made it read occupied, everything behind that boundary is
released. A reversal turns the list around."

| Part of option 8 | In the sources | Match |
|---|---|---|
| Release from the rear, in order | Sequence locking [1]; JMRI releases the oldest Section first (`DispatcherFrame.java:3114`) | Same |
| Clear counts only after occupied | Table 2, 18T "occupied and then clear" [3]; JMRI Entered then Exited [6] | Same |
| Everything behind the boundary at once | Interlockings release one section at a time, each behind the one before it [1]. JMRI loops until no further oldest Section can go (`:3096`) | Same result |
| The reading is taken at the boundary, at a point | Interlockings and JMRI read the whole section. Rocrail reads a point, and checks that the train fits the block | Differs |
| No rule on train length | Interlockings fix the minimum section length [1]. JMRI Head Only adds a length rule [6]. Rocrail limits early release by length [8] | Differs |
| After this train made it read occupied | Interlockings use order, not identity. JMRI sets Entered on any occupancy [6]. Rocrail attributes by locomotive [8] | Closest to Rocrail |
| A reversal turns the list around | No precedent found. An interlocking cancels or emergency releases [1]. JMRI flips Section directions and keeps allocation order [6] | No precedent |
| Overlap and next-signal conditions | Time release for overlaps, signal restored for block release [1] | Not in option 8 |
| A missed case leaves track locked | All sources | Same |

Reading of the table:

- The order of release and the condition "occupied, then clear" are what
  interlockings and JMRI do. Option 8 is the same kind of rule.
- The difference that matters is what the clear reading covers. An
  interlocking's clear means that no axle is anywhere in the section. A
  sensor's clear means that nothing is at the point. A train with a gap
  between two cars, or a rear car that does not trigger the sensor, reads
  clear at the point while part of the train is behind it. An interlocking
  avoids this with sections longer than the longest axle gap [1]. JMRI avoids
  it with resistance wheels on every car, or with the Head Only length rule
  [6, 7]. Rocrail avoids it by checking that the train fits and by limiting
  early release by length [8]. Option 8 as written does none of these. Its
  list of what the train occupies must hold the length of the train, or the
  boundary reading cannot be trusted.
- The sources give no way to build a whole-section reading from two point
  levels. A counting point counts axles, and a level does not. This is an
  inference from [1].
- A reversal has no precedent in the sources read. Option 8 would carry a
  rule that no source tested.
- Identity of a reading. Sequence order gives interlockings a defence against
  a stray reading with no identity. Option 8 relies on "after this train made
  it read occupied", which needs the dispatcher to attribute a reading to a
  train. Only Rocrail, of the sources, attributes readings.

This is a reading of the sources, not a recommendation.

## Unconfirmed

- The text of British standards on route release (RSSB GKRT0063, Network
  Rail NR/L2/SIG/30009 module E063). Only catalogue entries were seen [10].
- Whether an interlocking releases automatically after a reversal inside a
  route.
- The Rocrail source code. Everything about Rocrail is from the wiki.
- Rocrail's behaviour when a block's `in` event never comes.
- TrainController's manual and its behaviour in a missed case.
- Axle counter manuals from a maker. Axle counter facts are from Pachl and
  from Wikipedia [1, 5].
- JMRI behaviour for a train that reverses partway through a Transit.
- The default of the Train Detection setting in JMRI's Activate New Train
  window. Only the field's starting value in the code is confirmed.
- Pachl's PDF could not be downloaded from the host that serves it (a bot
  check). The text was read from an archived copy of the same file at
  `https://web.archive.org/web/2023/` plus the URL in [1].

## References

[1] Jörn Pachl, "Railway Signalling Principles", Edition 2.0, TU Braunschweig,
October 2021, CC BY-NC-ND 4.0. DOI
<https://doi.org/10.24355/dbbs.084-202110181429-0>, file
`https://leopard.tu-braunschweig.de/servlets/MCRFileNodeServlet/dbbs_derivate_00048517/Pachl_eBook_RSP_2-0.pdf`.
Pages cited by the printed page number: 10 (track circuit), 12 to 13 (axle
counter), 19 and 30 (train completeness), 37 to 38 (automatic block release),
41 (axle counter reset), 46 to 47 (locking and releasing routes), 60 to 61
(emergency route release).

[2] 49 CFR Part 236. Definitions: section 236.760 (Locking, approach),
236.767 (Locking, route), 236.768 (Locking, time), via
`https://www.law.cornell.edu/cfr/text/49/236.767`. Section 236.408 (route
locking where switches are power-operated), via
`https://www.law.cornell.edu/cfr/text/49/236.408`.

[3] Somsak Vanit-Anunchai, "Experience using Coloured Petri Nets to Model
Railway Interlocking Tables", EPTCS 156, 2014, pp. 17 to 28.
`https://arxiv.org/pdf/1407.3891`. Cited: section 2.2, pages 19 to 21.

[4] Christophe Limbrée, Quentin Cappart, Charles Pecheur, Stefano Tonetta,
"Verification of railway interlocking - Compositional approach with OCRA",
`https://arxiv.org/pdf/1605.06245`, section 3.5, page 8.

[5] Wikipedia, "Axle counter", `https://en.wikipedia.org/wiki/Axle_counter`,
sections on reset (conditional, unconditional, preparatory). A secondary
source, read on 2026-12-19.

[6] JMRI source, `https://github.com/JMRI/JMRI` at commit
`4b6929e8defd9920c3e6ad56006d85279c41d547`. Files under
`java/src/jmri/jmrit/dispatcher/`: `DispatcherFrame.java`,
`AllocatedSection.java`, `ActiveTrain.java`, `AutoActiveTrain.java`; and
`java/src/jmri/implementation/DefaultSection.java`.

[7] JMRI help, read on 2026-12-19: Dispatcher
`https://www.jmri.org/help/en/package/jmri/jmrit/dispatcher/Dispatcher.shtml`
(Allocated Sections Table, Auto Release, stopping, requirements for automatic
running); Activate New Train
`https://webserver.jmri.org/help/en/package/jmri/jmrit/dispatcher/NewTrain.shtml`
(Train Detection, Maximum Train Length); Blocks
`https://www.jmri.org/help/en/html/tools/Blocks.shtml`.

[8] Rocrail wiki, `https://www.rocrail-wiki.net/doku.php?id=<page>`, read on
2026-12-19: `sensors` (Sensors and Blocks), `block-gen-en` (Length, Free
previous block on enter, Accept a ghost train), `block-routes-en` (Event,
Free at off), `loc-details-en` (Free previous block on free or enter),
`loco:overlength-en`, `rocrailini-automode-en` (ghost options),
`route-perm-en`.

[9] TC-Wiki (TrainController), Silvio Richter, "Blockfreigaben", November
2019, `https://tc-wiki.de/images/4/49/Blockfreigaben.pdf`. A user note, not the
vendor's manual.

[10] RSSB standards catalogue, `GKRT0063`, "Approach Locking and Train Operated
Route Release", `https://www.rssb.co.uk/standards-catalogue/CatalogueItem/GKRT0063-Iss-1`.
Title and synopsis only; the standard was not read.

Repository facts: `control/GLOSSARY.md:813` (Sensor), `:580` (Lock);
`control/docs/dispatcher/DISPATCH.md:814` (Lock footprint) and `:859`
(Handoff follows the reading that releases), as of `c4446c91c`; option 8 and
the long-train run (#2155) from the body of
[#2157](https://github.com/rails49/rails49/issues/2157).
