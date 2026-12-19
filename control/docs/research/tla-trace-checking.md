# TLA+ trace checking and checking small layouts

Resolves [#2162](https://github.com/rails49/rails49/issues/2162). It serves
options 4 and 5 of
[#2157](https://github.com/rails49/rails49/issues/2157) and the map
[#2158](https://github.com/rails49/rails49/issues/2158).

Read on 2026-12-19. The code facts are as of `c4446c91c`. Web sources are
cited by number; the list is at the end. Nothing was installed or run on this
machine: every number about a tool is what its documentation or repository
says.

Each claim is tagged:

- [fact]: read in the source named.
- [inference]: this note's own reading or arithmetic on facts.
- [unconfirmed]: could not be confirmed from a source. It is stated only so
  the gap is visible.

## Short answers

1. Trace checking. A recorded sequence of events is checked against a TLA+
   spec by turning the sequence into a constraint on TLC: each spec action is
   enabled only when the next logged event names it, and the check passes if
   TLC can walk the whole log. Projects that did this: CCF (Microsoft), the
   Raft library of etcd, MongoDB (it abandoned the first attempt), and a
   WiredTiger study. The code emits one JSON line per event, with the event
   name and the changed variables. When every variable is logged, the check
   costs about one TLC state per event. When variables are left out, the cost
   can grow without limit. CCF has since dropped its TLA+ specs for Lean models
   (section 1.2).
2. TLC. One Java program that needs Java 11 or later, a jar of 2 to 5 MB, MIT
   licence. No document read says it reads the network when run, but the
   published scripts of CCF and etcd download the jar
   at run time and would need an install step instead. No source gives a
   speed that fits models of this size. Two published data points differ by a
   factor of 50 per state (section 2.4).
3. Small layouts. Nothing found proves either argument of option 4. The
   closest result, from railway interlocking work, shows that two trains are
   enough to find a collision in interlockings of a certain form, and it
   checks train lengths from a chosen finite set. It says nothing about the
   size of the layout. The literature that states a limit on layout size
   needs contracts at the edges of the piece checked. The run that shows the
   known bug in #2155 covers four named places in a path, so a small layout
   has at least that many (section 3).
4. Other tools. Section 4. In short: PlusCal changes how the spec is written,
   not what is checked. Quint adds types and a simulator but its code-check
   path has no Python driver and its checker downloads a second tool when run.
   Alloy can search over layouts as well as behaviours. Stateful
   property-based testing in Python tests the real code with no spec, and
   proves nothing.

## 1. How a trace is checked against a TLA+ spec

### 1.1 The published methods

Three methods exist. They differ in which side produces the sequence.

A. Trace as a constraint on TLC (code produces the sequence).

- [fact] Pressler, December 2018, describes the idea: capture execution traces
  of the system in logs and check them against the high-level spec with a model
  checker. It checks that some observed behaviours are allowed. It does not
  prove that all behaviours are, and the author says so ("hence the unsoundness
  of the approach") [8].
- [fact] Cirstea, Kuppe, Loillier and Merz, 2024, give the current form. They
  reduce validation to constrained model checking with TLC. The paper offers
  a Java API to log events, a set of TLA+ operators that tie a log to a spec,
  and scripts that run TLC. The page does not name a venue; it is an arXiv
  preprint, second version of 17 September 2024 [1].
- [fact] Their trace spec (section 4.2 of [1]) has one variable `l`, the
  current line of the log. It loads the log with `ndJsonDeserialize`. Each
  action is conjoined with `IsEvent("Name")`, which requires that line `l`
  names that event, applies the logged variable updates, and sets `l' = l + 1`.
  The log is accepted when `TLCGet("stats").diameter - 1 = Len(Trace)`. Deadlock
  checking is switched off.
- [fact] TLC also has a built-in option, `-loadTrace json file`, that loads a
  trace of states "to use as a constraint". It is not supported in simulation
  mode [10, `TLC.java` option help]. `USE.md` describes it as supporting
  "model-based testing and trace validation" [10].

B. Spec produces the sequence (model-based test-case generation).

- [fact] MongoDB used the TLC state graph, written out with `-dump dot`, as an
  exhaustive set of test cases for the merge rules of Realm Sync. For three
  clients each making one operation on a three-element array, a program parsed
  the graph and produced 4,913 C++ test cases. They covered 86 of 86 branches
  of the merge rules, against 18 of 86 for the 36 handwritten tests. The work
  took one engineer four weeks [7, section 5].
- [fact] Quint's model-based testing works the same way. `quint run --mbt`
  writes traces in the Informal Trace Format (JSON). Each state carries the
  action taken and the nondeterministic choices. A driver in the code under test
  replays each action and compares results [19, model-based-testing page].

C. Black-box operations with timestamps.

- [fact] OmniLink (UBC and MongoDB, January 2026) logs each public API call with
  a start and an end timestamp and searches with TLC for an order of the calls
  that the spec allows. It needs no change to the code under test. The
  evaluation covered C++ systems only [9].

Option 5 of #2157 is method A. Method B is not in options 4 or 5 and is a
candidate worth weighing against it (section 1.6).

### 1.2 Projects that use the methods

CCF (Microsoft)

- [fact] CCF checked its consensus and consistency specs against traces of its
  C++ code with method A and ran this in CI. The 2025 paper reports six bugs
  found, with trace validation among the means [2]. The CCF documentation
  links the paper as an NSDI 2025 PDF [3].
- [fact] On 2026-11-05 CCF removed the TLA+ specs and the tooling around them.
  The pull request says the Lean models "cover a wider scope" and "provide
  stronger guarantees: their safety properties are machine-checked proofs that
  hold for all model instances, rather than results of bounded model checking
  or simulation with TLC", and that maintaining both sets "is no longer
  worthwhile" [4]. The CCF documentation says the Lean replayers still check
  recorded C++ traces step by step, and that "A theorem about a model is not a
  theorem about the C++ implementation" [3].
- [inference] The project that is the standard example of method A kept method
  A and left TLA+ and TLC. The reason given is proof strength, not the cost of
  trace checking. This is the same direction as option 9 of #2157, which the
  map puts out of scope.

etcd Raft library

- [fact] `etcd-io/raft` keeps `Traceetcdraft.tla`, `etcdraft.tla`, a trace
  example and `validate.sh` under `tla/`. The Go library logs trace events
  when built with the `with_tla` tag. The trace file is newline-delimited
  JSON [6].
- [fact] Its README says validation of 3,000 traces "typically takes a few
  minutes", and that "the time increases non-linearly after that" [6].
- [fact] `validate.sh` downloads `tla2tools.jar` and
  `CommunityModules-deps.jar` when it runs, with `wget` [6, `validate.sh`].

MongoDB, replication in the server (method A, abandoned)

- [fact] Two engineers spent 10 weeks: 4 weeks of event tracing (570 lines of
  C++), 3 weeks to change the spec (252 lines of TLA+), 3 weeks for a Python
  post-processor (484 lines). They checked 5 handwritten tests and one
  randomised test. One handwritten test passed; four produced traces that
  broke the spec because of two discrepancies between the code and the spec.
  They did not deploy to CI and "abandoned the project after 10 weeks"
  [7, section 4].
- [fact] Reasons given: "complexities with concurrency and locking",
  discrepancies between models and implementation, and incomplete tool
  support. A spec written to document a design and to be model checked was not
  practical to trace-check; they would rewrite specs "to closely correspond to
  the implementation". Their limited change to the spec raised the state space
  from 42,034 to 371,368 states and the model-checking time from 2 seconds to
  14 minutes [7, sections 4.2.2 to 4.2.3].
- [fact] They also say that for a spec of the server's lock hierarchy
  (`Locking.tla`) the cost would again be nearly as high as for the first spec
  [7, section 4.2.5].

WiredTiger and others

- [fact] OmniLink found two transaction-conflict issues in WiredTiger
  (about 284,000 lines of code); setup took about two person-weeks [9].
- [fact] The paper of Cirstea et al. validates a two-phase commit spec, a
  key-value store with snapshot isolation, EWD 998 termination detection, two
  Raft implementations and CCF, and finds discrepancies in every case
  [1, sections 1, 4.3, 4.4].

### 1.3 What the code must emit

- [fact] One JSON object per line, in one total order. The framework of [1]
  writes an object per call to `log(eventName, args, clock)` with the variable
  changes since the last call. Entries are `{op, path, args}` per variable
  (Fig. 8 and appendix 0.D of [1]). The event name and arguments are optional.
  A scalar logical clock is supported [1, section 3].
- [fact] The etcd format requires an `event` field holding a trace event
  object, and says to run all instances on one machine writing one file "to
  preserve the causality of events across nodes" [6].
- [fact] Partial logs are allowed. TLC then fills in the missing values
  "non-deterministically" [1, section 4.2]. More missing information means more
  search and, in the paper's words, can cause "combinatorial explosion"; an
  imprecise log can also let TLC infer values and wrongly accept a trace
  [1, sections 4.1, 4.5].
- [fact] The unit of a logged step must match the unit of a spec action. The
  paper lists a step split in two by the code, or several steps merged into
  one, as a common cause of mismatch, and offers action composition in the
  spec as the remedy [1, sections 4.3, 4.4]. CCF added action composition to
  TLC for this [2, section 6.3].
- [fact] CCF added about 15 log statements at "linearization points", used one
  global clock, logged only values that are constant in space such as log
  lengths, and drove the code from a deterministic scenario driver with
  unrelated parts mocked [2, section 6.1].
- [fact] The Java instrumentation library of the authors of [1] is for Java
  only [12]. I found no published Python emitter.
- [inference] The format is plain JSON lines, so a Python emitter is a few
  lines. The dispatcher's `Table` is a frozen, hashable value
  (`control/src/tc49/dispatcher/table.py:181`), and each transition returns
  effect records (`table.py:636` to `table.py:716`). A logger could write
  the event and the full table after each step, which is the case where [1]
  reports about one state per event (section 1.5).

### 1.4 What the check needs

For method A with TLC:

- [fact] A JVM and `tla2tools.jar`. The ndjson parser is the `Json` module.
  It is in the jar from the 1.8.0 line (`StandardModules/Json.tla` on
  `master`) and not in v1.7.4: that tag's `StandardModules` directory has no
  `Json.tla` (read through the GitHub contents API on 2026-12-19) [10].
  `Json` is also in the Community Modules [11].
- [fact] The trace spec of [1] reads the log path from `IOEnv.TRACE_PATH`,
  and etcd passes it as the environment variable `JSON`. `IOUtils` and
  `IOEnv` are in the Community Modules (`modules/IOUtils.tla`), not in the jar
  [1, section 4.2; 6, `validate.sh`; 11]. The documentation of `ndJsonDeserialize`
  asks for an absolute file name [10, `Json.tla`]. Passing the path another
  way, such as a string constant in the `.cfg` file, is [unconfirmed].
- [fact] The authors of [1] keep Python scripts around TLC
  (`scripts/tla_trace_validation.py`, `scripts/trace_merger.py`; MIT licence,
  6 stars on 2026-12-19) and require Java 17 or later and TLA+ tools 1.8.0 or
  later [12].
- [fact] "TLC cannot be run twice in a row from within the same process"
  [10, `USE.md`]. [inference] Each TLC run is therefore its own JVM process.
  The etcd spec checks many traces from one file in one run (its README
  limits this with `MAX_TRACE`), so a gate can put all its scenarios in one
  file to pay the start-up once [6].
- [fact] A failed check gives no counterexample, only a failure. The debugger's
  breakpoints and a graph of the states reached are the means to find the step
  that failed [1, section 4.2; 2, section 6.3].

### 1.5 How long it takes

- [fact] With every variable and event logged, the number of distinct states
  TLC visits is about the number of events. Examples from Fig. 5 of [1]
  (all variables and events with arguments): a trace of 17 events gave 19
  states; 90 events gave 91; 109 events gave 111; 308 events gave 310.
- [fact] With only variables, or only event names, it grows fast. Fig. 5 of
  [1] gives two numbers for such runs, which I read as breadth-first and
  depth-first search. Event names only, two-phase commit with 12 resource
  managers, 73 events: 2.5 million states breadth-first, 27,000 depth-first.
  With 16 resource managers and 90 events: breadth-first did not finish
  within the paper's one-hour limit (my reading of the infinity sign; the
  caption does not say), depth-first 557,000 [1, section 4.5].
- [fact] CCF: validation against the consistency spec took "less than a
  second" with depth-first search and about an hour with breadth-first search
  [2, section 6.3].
- [fact] CCF effort: driver and logging changes about one day; the trace spec
  for consensus, 400 lines, "two engineer-months, spread over four months";
  consistency trace validation about one engineer-week [2, section 6.5].
- [fact] etcd: a few minutes for 3,000 traces, then non-linear [6].
- [fact] MongoDB: checking traces of hundreds of events was workable;
  thousands of events was "impractically slow" with the method used then
  [7, section 4.2.4].
- [unconfirmed] The start-up time of one TLC process (JVM start, parsing of
  the spec and the standard modules). No source gives a figure. It matters
  because each run is a new process (section 1.4) and a folder's gate has 90
  seconds.

### 1.6 What this means for option 5

- [inference] The dispatcher is a deterministic function of its events, and
  its state is a value that can be logged whole. That is the simple case in
  [1]: log every variable, and cost grows with the trace, not with a search.
  The cases that caused trouble for MongoDB were concurrency, state that is hard to
  snapshot, and a spec written at a different level from the code
  [7, section 4.2]. Whether `Table` and the spec can be kept at the same
  level is the open question. The published costs are 10 weeks at MongoDB,
  where the attempt was abandoned, and two engineer-months for the consensus
  trace spec at CCF, where it was kept.
- [inference] Method A checks only the scenarios someone writes. Method B
  enumerates every behaviour of the spec on the small layout and replays
  each into the Python. For a deterministic code under test and a spec with a
  few thousand states this is the check that covers the whole small scope on
  the code side, as the Realm Sync work did (4,913 cases, all branches
  covered). The cost is an adapter from spec actions to Python calls and a
  comparison of the Python state to the spec state after each step. Method B
  is not in options 4 or 5.
- [fact] Both methods check examples, not all behaviours. The Quint page says
  model-based testing and trace validation "won't give you a proof that your
  code is correct" [19]. The CCF documentation says trace validation checks
  only the recorded executions and "relies on the instrumentation recording
  them completely and accurately" [3].

## 2. What TLC needs

### 2.1 Versions, size, licence, runtime

| Item | Version read | Size | Licence | Needs |
| --- | --- | --- | --- | --- |
| `tla2tools.jar`, release line 1.7 | v1.7.4, 2024-08-05 | 2,274,532 bytes | MIT | Java 11 or later |
| `tla2tools.jar`, release line 1.8 | v1.8.0 "Clarke", jar built 2026-12-16 | 4,515,105 bytes | MIT | Java 11 or later |
| `CommunityModules-deps.jar` | 202612160103 | 4,930,784 bytes | MIT | only for `IOUtils` and other community modules |

- [fact] The tools "require Java 11+ to run". The jar holds TLC, the parser
  (SANY), the PlusCal translator and the LaTeX printer. `java -jar tla2tools.jar`
  runs TLC. [10, README, `USE.md`]
- [fact] The 1.8.0 release is rebuilt: "every commit to the master branch is
  built & uploaded to the 1.8.0 Clarke release". The same URL therefore serves
  different jars on different days; the digest of the jar read on 2026-12-19 was
  `sha256:b6cd3c359d6b9f5ee8af6699fb8e0e87606cbbff644954fbe79fd8f4b68da6f7`
  [10, README and the GitHub release record]. v1.7.4 is a fixed release;
  its release notes list a sha1 of `bee4a54f3ee3d4afc347c3240ec2d9e93b075104`
  for the jar [10].
- [fact] The TLA+ Toolbox is "no longer actively maintained"; the VS Code
  extension (MIT) and the command line are the supported ways in [10, v1.8.0
  release notes]. Neither the Toolbox nor an editor is needed for a gate.
- [fact] TLC is written in Java and the documented install is the jar [10].
  [inference] Java bytecode is the same on both machines, so one jar serves an
  Apple silicon Mac and a Linux runner; what differs is the Java runtime.
  The 1.8.0 release also has a Toolbox build for macOS on aarch64 (asset
  `TLAToolbox-1.8.0-macosx.cocoa.aarch64.zip`, 246 MB) [10].

### 2.2 Java on the two machines

- [fact] A 4-core Linux runner: GitHub-hosted `ubuntu-latest` for a public
  repository has 4 vCPU, 16 GB of memory and 14 GB of disk, x64. For a private
  repository it has 2 vCPU and 8 GB [21].
- [fact] That image (Ubuntu 24.04, image version 20261129.29.1) has Java 8,
  11, 17 (the default), 21 and 25 installed [21].
- [fact] Adoptium's supported-platforms page lists macOS on Apple silicon and
  Linux on x64 and ARM 64-bit as platforms. The page I could read did not show
  which Java versions each platform has; that is [unconfirmed] [22].
- [unconfirmed] Whether any TLC release has a known problem on Apple silicon.
  I found none in the repository's README or `USE.md`; I did not search the
  issue list.

### 2.3 No network at run time

- [fact] Nothing in the TLC command-line documentation or in `USE.md`
  describes a network access by TLC [10]. [unconfirmed] That the jar makes
  none: I did not read the source for it.
- [fact] The scripts of etcd and CCF fetch tools when they run. etcd's
  `validate.sh` downloads both jars with `wget`; CCF's CI workflows call
  `install_deps.py` and install a Java runtime from the package manager
  [6; 5].
- [inference] The root `AGENTS.md` allows one network step in a gate's install:
  "the fetch of a pinned, sha256-checked model". A pinned jar with its sha256
  in the repository fits that rule. A Java runtime is not a Python package, so
  the folder's lock-file check does not cover it; the pin would need its own
  check that the jar and the runtime version are the ones expected.
- [fact] The root rule that no test asserts how much happened in real time
  matters for the settings: TLC's simulation can be bounded by a count of
  traces and a depth (`-simulate num=N`, `-depth N`, `-seed N`), and CCF's
  simulation job in pull requests used a wall-clock quota of 300 seconds
  (`--max-seconds 300`) beside a count (`--num 500 --depth 50`) [10,
  `current-tools.md`; 5].

### 2.4 How long models of this size take

- [unconfirmed] No source states the time for a spec of this kind. The state
  count depends on the spec, and there is no spec yet. Any number below is
  arithmetic on published data, not a forecast.
- [fact] Two data points from one project, hardware not stated in the passage:
  42,034 states in 2 seconds, and 371,368 states in 14 minutes, for two
  versions of the same Raft spec, the second with "limited changes" that made
  it closer to the code [7, section 4.2.3].
- [inference] That is about 21,000 states per second and about 440 states per
  second. In 90 seconds, on those rates, about 1.9 million and about 40,000
  states. The rate depends on the spec, so a gate budget is set in states by a
  first run, not by a rate taken from another project. The state count that
  TLC prints at the end of a run is the number to read.
- [fact] CCF split its runs by cost. Pull requests ran a 10-minute simulation
  job and trace validation. Exhaustive model checking of its specs ran weekly
  on a larger runner (label `gha-vmss-d16av7`; the 16 in the label is not
  explained in the file). The paper reports 48 hours of exhaustive model
  checking on a 128-core machine [5; 2, section 7]. The paper also says
  exhaustive checking was too slow for CI at the scale chosen, so the state
  space was limited by bounds [2, sections 4, 8].
- [fact] TLC runs with one worker unless told otherwise. `-workers auto` uses
  one thread per core, and `-Dtlc2.tool.fp.FPSet.impl=tlc2.tool.fp.OffHeapDiskFPSet`
  is the documented setting for many cores. `-fpmem` sets the memory for
  state fingerprints (default 0.25 of memory). etcd's script uses
  `-XX:+UseParallelGC` and `-fpmem 0.9` [10, `current-tools.md`; 6].
- [fact] For a railway comparison with a different tool: the Swansea group
  checked collision, derailment and run-through freedom of two interlockings
  with ProB 1.3.6 on a quad-core 3.2 GHz PC. A station with two trains took
  9,093 states and 1 minute 22 seconds; a single junction took 64,733 states
  and 15 minutes 13 seconds [16, section 5.2, Fig. 8]. That is a different
  tool and a different model, in a paper published in 2014; it is a scale for
  the size of a station model, not a TLC speed.

## 3. What supports and what limits "a mistake shows on a small layout"

### 3.1 The general hypothesis

- [fact] The small scope hypothesis is Jackson's. Coppit et al. state it as:
  "any given fault is likely to be revealed by testing some small input and
  that testing all inputs up to some small scope thus suffices to reveal a
  high proportion of faults" [14, section 1]. I did not read Jackson's book
  (Software Abstractions); this is the statement as quoted in [14].
- [fact] The evidence in [13] (Marinov, Andoni, Daniliuc, Khurshid, Rinard,
  MIT CSAIL) is a test of exhaustive testing of linked data structures with
  Korat, using injected faults (mutants). It reports that exhaustive testing
  within a small scope "can detect almost all faults and achieve complete code
  and specification coverage", and does better than random tests of the same
  number drawn from larger inputs. The venue and year are not in the text I
  read.
- [fact] Coppit et al. (a study with Alloy and TestEra) say early
  research shows the approach reveals faults in "small systems with inputs of
  low structural complexity", but that its use "for larger systems with more
  complex input structures remains unclear". Their one experiment found
  nontrivial faults, but only after they split the specification, because a
  direct translation "failed to generate inputs to meaningful bounds" [14,
  abstract and section 1].
- [inference] The evidence is for sequential code over data structures and
  for injected faults. I found no study of it for lock rules, for
  concurrent protocols with timing, or for faults that need a long history to
  appear.
- [inference] Marinov et al. choose the scope by mutation: the smallest scope
  where the tests kill enough mutants [13, section 1.1]. The same method fits
  here: put each past fault (#1956, #2155, #2153) back into the spec or the
  code, and find the smallest layout and train set where TLC finds it. That
  tests the claim on this system.

### 3.2 Cutoff results

- [fact] A cutoff result states the size c such that a property holding on
  every system up to size c holds on every size. Emerson and Kahlon (2000)
  prove cutoffs for systems of many identical processes, given as
  synchronization skeletons, with guards that are all conjunctive or all
  disjunctive, and properties in indexed CTL* without the next-time
  operator. The cutoff is the number of local states of a process plus 2.
  They note that the parameterized problem "is undecidable in general" [15,
  abstract, section 1].
- [fact] A later paper by the same authors, at TACAS 2002, applies the idea to
  resource allocation systems, including the dining philosophers. I read only
  its abstract as summarised in search results, not the paper [15].
- [inference] These results are about the number of processes, not about the
  shape of a graph. A layout is a graph of different blocks, not a family of
  identical processes, and the dispatcher's guards are not shown to be
  conjunctive or disjunctive. I found no cutoff theorem for track layouts.
- [fact] The same report says the cutoff systems are exponential in the
  template size, so a cutoff is not always small [15, section 1].

### 3.3 Railway interlockings

- [fact] James, Moller, Nguyen, Roggenbach, Schneider and Treharne (Science of
  Computer Programming 96, 2014) model trains of any length and show that "it
  is enough ... to consider only two trains when verifying safety conditions":
  a collision with any number of trains and lengths implies a collision with
  two. Derailment and run-through need one train [16, abstract, Corollary 1,
  Theorem 3].
- [fact] The result holds for scheme plans that meet four static
  well-formedness conditions on the release, clear, normal and reverse tables
  and on routes (definition 2), and the proof is a simulation argument: a
  run without some trains can copy the others, because releasing the locks of
  a removed train frees "the locks of any route that contains a track segment
  occupied by" it [16, sections 4.1, 4.2, conditions (7) to (9)].
- [fact] Train lengths are not reduced to a few cases by a theorem. The
  authors check each combination of lengths from a chosen finite set, 40 m and
  200 m, on a station and a junction. State counts changed little with length
  (9,093, 8,931 and 8,769 states for the station) [16, section 5.2, Fig. 8].
- [inference] This supports a small number of trains. It does not say
  anything about the number of blocks. It covers safety (no collision) and
  not whether track is released when it should be, which is the subject of the
  candidate properties 3 and 9 in #2157. Conditions (7) to (9) of the proof
  assume that the locks of a removed train are released; #2155 is a failure
  to release.
- [fact] For the size of the station, the railway literature I found goes the
  other way. Limbrée, Cappart, Pecheur and Tonetta write that larger stations
  hit state-space explosion in a plain model, and split a station into
  components verified separately with contracts [17, abstract]. Busard et al.
  model-check a real-size station with NuSMV [17, abstract]; the page gives no
  size or time.
- [inference] "Verify the pieces separately" is a locality argument that needs
  stated assumptions at each cut. It is not free.

### 3.4 The two arguments of option 4 tested

Argument 1: a train's length matters only through which sensors it covers at
once, so a model that covers each case of that is enough.

- [fact] The dispatcher reads sensors, not lengths:
  `control/docs/dispatcher/SAFETY.md` says the release rule "handles both
  without the dispatcher knowing how long the train is".
- [inference] This is an argument by abstraction, and I found no published
  result that states or proves it. The published work keeps lengths and tries
  a finite set of values [16]. The four cases of option 4 are an ordered
  list: length against the gap between two sensors, against one block, and
  against two blocks. That the cases past the fourth add nothing is an
  inductive claim with no source; the model would need a path of at least
  three blocks to test it.
- [inference] A length does not fix which sensors a train covers; its position
  does too. A model that fixes one position per length would miss cases. The
  cleaner form is to let the model choose any run of consecutive sensors up
  to a limit as "covered", which includes every length and every position.
- [inference] The argument is about length only. The #2157 text lists other
  inputs that the dispatcher meets: stock left behind, readings that no train
  could make, a reversal, sensors that are unknown. Each is a separate input
  to the model, not a case of length.

Argument 2: the rules act one boundary at a time, so a mistake on a large
layout shows on a small piece of it.

- [fact] The nearest published form is the compositional work in section 3.3,
  which needs contracts at the cuts, and the cutoff theorems in section 3.2,
  which cover identical processes with restricted guards. Neither gives this
  claim for a layout graph.
- [fact] The map ([#2158](https://github.com/rails49/rails49/issues/2158)) names
  a run for #2155: a 1741 mm train over C3b, C3a, CW, A1. The source issue
  says the `at_far` drop deleted the only record that would have released
  C3b ([#2157](https://github.com/rails49/rails49/issues/2157)).
- [inference] The run is a path of four places and a train long enough to
  span several of them. The smallest model that shows this fault has at
  least that many places and a train of that kind. A layout of two or three
  places would not show it, so it would fail the test of section 3.1. A rule
  that "acts one boundary at a time" still depends on a history of several
  boundaries, because here a lock is set at one boundary and released at
  another.
- [fact] A bounded check covers the scope and the number of steps it is given.
  Alloy 6 offers an unbounded check through NuSMV or nuXmv, which the user
  installs [18, alloy6 page]. [inference] A small TLC model has the same limit
  as a bounded Alloy check: it says nothing about sizes it did not run.

What would test the claim, from the sources:

1. Choose the scope by mutation, as in [13]: reintroduce each past fault and
   record the smallest layout and train set where TLC finds it.
2. Write the rule that makes the cut explicit (a lock set at one boundary is
   released at another) as a property of the spec, so the cut has a stated
   assumption, as [17] needs.
3. State what is not covered: the number of trains beyond two, a layout with
   a feature absent from the small ones, and anything liveness-like. [16]
   covers collision for two trains only, and the cutoffs in [15] cover
   identical processes only.

## 4. What the other tools would give

PlusCal

- [fact] PlusCal is "a language for writing algorithms—especially concurrent
  and distributed ones" that looks like a small programming language. A
  PlusCal algorithm is translated to a TLA+ model that the TLA+ tools check.
  Lamport says engineers often find it easier to learn than TLA+, and that it
  cannot structure complex models as well as TLA+ [23]. The translator is in
  `tla2tools.jar` (`java pcal.trans`) [10].
- [inference] It gives a spec that reads like the code, which helps if the
  spec is to match the code's steps (section 1.3). It gives no check that TLC
  does not already give, because it is TLC that runs. A trace check still
  needs a trace spec in TLA+ against the translated text. [unconfirmed] How
  PlusCal labels set the size of an atomic step: the page I could read does
  not say.

Quint

- [fact] Quint (Apache-2.0; v0.35.0, 2026-11-27) is a language based on the
  Temporal Logic of Actions with type checking and tooling. Installed with
  `npm i @informalsystems/quint -g`, from Homebrew, from Nix, or as a binary
  (macOS arm64 98.7 MB, Linux x64 135 MB, Linux arm64 136 MB in the release)
  [19].
- [fact] `quint run` simulates. `quint verify` uses Apalache, which "is
  automatically downloaded and invoked" and needs a JDK of version 21 or later;
  TLC is an alternative backend. Apalache is a bounded symbolic checker
  (`--max-steps`, default 10) and its temporal property support is "partial".
  Apalache v0.63.0 is a 192 MB archive, Apache-2.0 [19].
- [fact] For code checks, `quint run --mbt` writes traces in the Informal Trace
  Format and a driver replays them (method B). Official instructions are for
  Rust (now deprecated in favour of `quint-connect`, a Rust library, Apache-2.0);
  the page names no Python option, and says that others have done it in Go,
  C++ and Java. The trace-validation section of the page is a stub [19].
- [inference] It gives types, a simulator, and a code-replay path in the
  direction of method B. It does not give a Python driver, a settled path for
  method A, or an unbounded check; the verify step fetches a second tool when
  run, which a gate cannot do, so Apalache would have to be installed ahead
  and pinned. The projects named in section 1.2 used TLA+ with TLC, not Quint.

Alloy

- [fact] Alloy 6.2.0 (2025-01-09) is a self-contained jar (21 MB; macOS arm64
  zip 49 MB) with bundled SAT solvers; it needs Java 17 or later. The licence
  file starts with the note "THIS IS NOT VALID YET! CURRENTLY CODE IS UNDER MIT
  LICENSE" and then gives the Apache 2.0 text; GitHub's licence field reads
  "NOASSERTION" [18].
- [fact] Alloy 6 added mutable state (`var`) and linear temporal logic. Bounded
  checks run over traces of a stated number of steps (default 10). A complete
  check needs NuSMV or nuXmv, installed by the user [18, alloy6 page].
- [inference] It differs from TLC in that the layout can be left open: the
  solver searches over all layouts up to a size as well as over behaviours,
  where TLC takes a fixed layout as a constant. That suits the question of
  which layout size is enough. I found no trace-validation tooling for Alloy
  and no project that checks code traces against it.

Stateful property-based testing in Python (Hypothesis)

- [fact] Hypothesis 6.177.1 (2026-12-17), MPL-2.0, Python 3.11 or later. A
  `RuleBasedStateMachine` has `@rule` methods, `@precondition` filters and
  `@invariant` checks that run after every step; Hypothesis generates
  sequences of rules and reports a failure as a short program. Settings:
  `max_examples` 100, `stateful_step_count` 50; on CI, `derandomize` defaults
  to true and `deadline` to none [20].
- [inference] It tests the real code with no emitted trace, no spec language,
  no Java and no second tool beyond a Python package in the lock file. The
  model of the rules is Python, either a simple reference version of the table
  or invariants over the real table. It gives no statement of the rules apart
  from the code, no exhaustive check of a small layout, and no argument about
  deadlock over all sequences. The Hypothesis page I read does not claim
  coverage of all sequences. It answers a different question from TLC: is the
  code consistent with a model of its own rules.

## 5. What could not be confirmed

- The start-up time of a TLC process, and the time of any TLC run for a
  spec of this kind.
- Whether `ndJsonDeserialize` can take its path from a constant in the `.cfg`
  file and so do without `IOUtils`.
- Whether TLC makes any network access at run time (not found in the
  documentation; the source was not read).
- Which Java versions Adoptium builds for Apple silicon (the platform is
  listed; the version table was not readable).
- Jackson's own statement of the small scope hypothesis (the book was not
  read); the venue and year of [13] and [14].
- The full text of the TACAS 2002 paper on resource allocation systems [15].
- Why CCF chose Lean beyond the pull request text.
- Any published argument that train length matters only through the sensors
  covered, or that rules acting at one boundary at a time make a small layout
  enough. None was found.

## References

Read on 2026-12-19. "Search summary" means I read only what a search result
said about the page.

1. Cirstea, Kuppe, Loillier, Merz. Validating Traces of Distributed Programs
   Against TLA+ Specifications. arXiv:2404.16075v2.
   https://arxiv.org/abs/2404.16075 and https://arxiv.org/html/2404.16075v2
2. Howard et al. Smart Casual Verification of CCF's Distributed Consensus and
   Consistency Protocols. arXiv:2406.17455, version 1 read.
   https://arxiv.org/html/2406.17455v1 (sections 4, 6.1 to 6.5, 7, 8; the last
   18,000 characters of the page were not read).
3. CCF documentation, Formal Verification and Trace Validation.
   https://github.com/microsoft/CCF/blob/main/doc/architecture/verification.rst
4. CCF pull request 8663, Remove TLA+ specifications and associated tooling,
   merged 2026-11-05. https://github.com/microsoft/CCF/pull/8663
5. CCF workflows before that change, at commit `e173bb2`:
   https://github.com/microsoft/CCF/blob/e173bb242ac16c793d138f821f5dcd2c76dce819/.github/workflows/tla-shallow.yml
   and `ci-verification.yml` in the same directory (first 70 lines of each
   read).
6. etcd-io/raft, `tla/README.md` and `tla/validate.sh`.
   https://github.com/etcd-io/raft/tree/main/tla
7. Davis, Hirschhorn, Schvimer. eXtreme Modelling in Practice. PVLDB 13(9),
   2020. https://arxiv.org/abs/2006.00915 (sections 4 and 5 read in the PDF).
8. Pressler. Verifying Software Traces Against a Formal Specification with
   TLA+ and TLC, December 2018. https://pron.github.io/files/Trace.pdf (first
   page read).
9. Hackett et al. Trace Validation of Unmodified Concurrent Systems with
   OmniLink, arXiv:2601.11836v1. https://arxiv.org/html/2601.11836v1 (the last
   25,000 characters were not read).
10. TLA+ tools: https://github.com/tlaplus/tlaplus (README, `USE.md`,
    `general/docs/current-tools.md`, `tlatools/org.lamport.tlatools/src/tlc2/TLC.java`,
    `StandardModules/Json.tla`, the v1.7.4 and v1.8.0 release records).
11. TLA+ Community Modules. https://github.com/tlaplus/CommunityModules
12. trace_validation_tools. https://github.com/lbinria/trace_validation_tools
13. Marinov, Andoni, Daniliuc, Khurshid, Rinard. An Evaluation of Exhaustive
    Testing for Data Structures. MIT CSAIL.
    https://users.ece.utexas.edu/~khurshid/papers/MarinovETAL03Evaluation.pdf
14. Coppit, Yang, Khurshid, Le, Sullivan. Software Assurance by Bounded
    Exhaustive Testing.
    https://users.ece.utexas.edu/~khurshid/papers/BET.pdf
15. Emerson, Kahlon. Reducing Model Checking of the Many to the Few. Technical
    report TR-00-03, University of Texas at Austin, 2000 (CADE 2000), read in
    full: https://www.cs.utexas.edu/ftp/techreports/tr00-03.pdf. Model Checking
    Large-Scale and Parameterized Resource Allocation Systems, TACAS 2002
    (search summary only): https://doi.org/10.1007/3-540-46002-0_18
16. James, Moller, Nguyen, Roggenbach, Schneider, Treharne. On modelling and
    verifying railway interlockings: Tracking train lengths. Science of
    Computer Programming 96 (2014) 315 to 336.
    https://csrail.swansea.ac.uk/Pubs/pdf/scp14.pdf
17. Limbrée, Cappart, Pecheur, Tonetta. Verification of railway interlocking:
    Compositional approach with OCRA. https://arxiv.org/abs/1605.06245 .
    Busard, Cappart, Limbrée, Pecheur, Schaus. Verification of railway
    interlocking systems. EPTCS 184, 2015. https://arxiv.org/abs/1506.03554
    (abstracts only).
18. Alloy. https://github.com/AlloyTools/org.alloytools.alloy (README,
    `LICENSE`, release v6.2.0) and https://alloytools.org/alloy6.html
19. Quint. https://github.com/informalsystems/quint (README, release v0.35.0),
    https://quint.sh/docs/getting-started,
    https://quint.sh/docs/model-checkers,
    https://quint.sh/docs/model-based-testing,
    https://github.com/informalsystems/quint-connect, and Apalache
    https://github.com/apalache-mc/apalache (release v0.63.0).
20. Hypothesis. https://hypothesis.readthedocs.io/en/latest/stateful.html ,
    https://hypothesis.readthedocs.io/en/latest/reference/api.html , and the
    PyPI record for version 6.177.1.
21. GitHub-hosted runners:
    https://docs.github.com/en/actions/reference/runners/github-hosted-runners
    and the Ubuntu 24.04 image list
    https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2404-Readme.md
22. Adoptium supported platforms. https://adoptium.net/supported-platforms/
23. Lamport, The TLA+ high-level view (PlusCal section).
    https://lamport.azurewebsites.net/tla/high-level-view.html
