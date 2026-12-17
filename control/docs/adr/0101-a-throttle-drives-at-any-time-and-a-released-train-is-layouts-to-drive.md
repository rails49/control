# A throttle drives at any time, and a released train is `layout`'s to drive

Resolves [#1976](https://github.com/rails49/rails49/issues/1976). Supersedes
[ADR-0081](0081-a-throttle-drives-outside-a-grant-and-a-release-keeps-its-speed.md)
and
[ADR-0083](0083-a-train-released-standing-mid-move-is-given-its-grants-speed.md).

A person standing at a platform wants to back a train up a few centimetres. If
the lever works only within a granted move, that takes a request. ADR-0081 let
a throttle drive at any time.

ADR-0081 also had a train released in `automatic` keep the person's speed until
its move ended, and ADR-0083 made an exception of a train that stands. Since
[#1659](https://github.com/rails49/rails49/issues/1659) `layout` asks every
train it drives its speed limit along the way, a released one included. So a
released train can change speed before its move ends, and neither ADR says so.
This one restates what holds of both.

## Decision

1. **A throttle drives the train it holds at any time,** granted move or not.
   It may run the train either way, nose-first or tail-first, as a driver with
   a reverser can on a real locomotive.
2. **Leaving the block is the person's responsibility.** Nothing in the
   software stops a held train at its block's ends. The block it runs into is
   disputed, and the other trains run
   ([#1154](https://github.com/rails49/rails49/issues/1154)).
3. **The end of a granted move stops the train,** whoever drives it. A held
   train is stopped at its block's far sensor, on that sensor's first
   `occupied` report. What the throttle has to send before the train moves
   again is in
   [layout/README.md](../layout/README.md#who-drives-and-a-persons-throttle).
   When a train `layout` drives is stopped is in its
   [*Arrival*](../layout/README.md#arrival).
4. **Dead rails refuse the lever.**
5. **Released in `manual`, a train stops.** `layout` writes `0.0`.
6. **Released in `automatic` mid-move over live rails, a train is `layout`'s
   to drive.**
   - Running, it goes on at the speed last asked of it, the lever's where the
     person has moved it. Where that is above its speed limit, it goes to the
     limit. The release itself asks no running train a higher speed.
   - Standing, or slowing to the lever's `0`, it is given its limit.
   - From then on it is asked its limit, up or down, where any train `layout`
     drives is. The moments are under *When it is asked* in
     [layout/README.md](../layout/README.md#the-traction-write).
   - What a release does to a train that is braking for a centered stop, or in
     another case of its own, is in
     [layout/README.md](../layout/README.md#who-drives-and-a-persons-throttle).
7. **Released in `automatic` with no move outstanding, or over dead rails, a
   train stops.** `layout` writes `0.0`, so no speed waits on a row for the
   power to come back.

The person's speed is kept at the release so that a train a person runs slowly
does not lurch as they let go. It is not kept to the end of the move because
the train is `layout`'s from the release. Held at a slow speed under `stop`,
it would crawl the whole block
([#1919](https://github.com/rails49/rails49/issues/1919)).

## Consequences

- A person can drive a train out of its block, and the block it runs into
  takes no train while it is disputed.
- A released train can speed up at a sensor or a signal with nobody touching
  it.
- A person who wants a train to stay put mid-move holds it. A release hands
  the move back to `layout`.

## Considered

- **Let the lever move a train only within its own block.** Nothing detects
  where in its block a train is, so the software cannot tell a train backing
  to the platform end from one about to leave.
- **A "Go to" list on the throttle that makes a request.** It moves a train to
  another block, not a few centimetres.
- **Keep the person's speed until the move ends.** This is ADR-0081's rule. A
  train released at a slow speed holds its route for as long as it takes to
  crawl to the far sensor.
- **Keep a standing train at 0.** It stands with its route held until someone
  drives it to the far sensor.
- **Raise a train running below its limit at the release.** A train a person
  was running slowly lurches.
