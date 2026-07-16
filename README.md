<br>
<p align="center">
  <img src="https://i.imgur.com/Du0sDkO.jpeg" height="400">
</p>
<br>
<p align="center"><em>This project has been created as part of the 42 curriculum by mhummels</em></p>

## Description

**Fly-In** is a project focused on graph theory, algorithmic pathfinding, and multi-drone scheduling. The goal is to route a fleet of drones from a start zone to an end zone across a weighted, capacity-constrained graph in the fewest possible simulation turns.

The project gives a lot of creative liberty to the student: any Python UI library is allowed, and the algorithm design is entirely open. This makes it a refreshing contrast to previous 42 projects such as `A-Maze-Ing`, where the only allowed UI library was 42's own MLX.

The visualizer can also parse and replay the output of **other students' Fly-In implementations** — just pass their solution file with the `-s` flag. It will render the playback, rate each move against this project's own algorithm, and flag any cheating.

---

## Instructions

### Dependencies

Install dependencies with:
```bash
make install
```

### Run

**With make (recommended):**
```bash
make run [path_to_map]
```
> Due to how the Makefile handles arguments, only the map path can be passed to `make run`. For optional flags use the uv command directly.

**With uv:**
```bash
uv run python3 main.py [path_to_map] [optional_args]
```

### Optional arguments

| Flag | Argument | Description | Default |
|------|----------|-------------|---------|
| `-pwarn` | — | Print non-fatal warnings | off |
| `-Werror` | — | Treat all warnings as errors and exit | off |
| `-s` | `<path>` | Path to a solution file to replay in the visualizer | — |
| `-op` | `<path>` | Path and name for the output solution file to save | `output.txt` |
| `-r` | `<int>` | Look-ahead recursion depth for restricted zone entries (clamped to 0–10) | `0` |
| `-sound` | - | Activates sound playback. | off |

### Makefile targets

| Target | Command | Description |
|--------|---------|-------------|
| `install` | `make install` | Install dependencies via `uv sync` |
| `run` | `make run [map]` | Run the simulation (map path as first extra arg) |
| `debug` | `make debug [map]` | Run with Python's built-in `pdb` debugger |
| `lint` | `make lint` | Run `flake8` and `mypy` with standard flags |
| `clean` | `make clean` | Remove `__pycache__` and `.mypy_cache` directories |

---

## Algorithm

The routing algorithm runs in two phases before the simulation starts, then schedules drone movements turn by turn.

### Phase 1 — Reverse Dijkstra scoring
<br>
<p align="center">
  <img src="https://i.imgur.com/SKUNsr3.gif" height="400">
</p>
<br>
<p align="center"><em>Dijkstra Demo on Map: 06_dijkstras_redemption</em></p>

A reverse Dijkstra is run from the **end hub**, propagating distance-from-end scores to every hub on the map. Zone movement costs (normal: 1, restricted: 2, priority: 1) are factored in. This gives every hub a `dist_from_end` score used to guide drone decisions.

Complexity: `O((V + E) log V)` — V hubs, E connections.

### Phase 2 — Path rescoring (load balancing)
<br>
<p align="center">
  <img src="https://i.imgur.com/7xP5yqR.gif" height="400">
</p>
<br>
<p align="center"><em>Rescoring Demo on Map: 04_priority_challenge</em></p>

After scoring, the algorithm finds the first fork in the graph and identifies all equally-cheap paths. To spread drones across parallel routes rather than funnelling them into one:
- Each path leading to a **distinct endpoint** gets its entry hub buffed by `-0.1`
- Priority zone entry hubs get a stronger buff of `-0.2`

This prevents convoy-style bottlenecks on maps with symmetric path costs.

Complexity: `O(V + E·V)` — absorbed into overall pre-processing.

### Phase 3 — Turn-by-turn scheduling

Each turn, drones are sorted by their current `dist_from_end` score (closest to end moves first). Each drone greedily picks the best reachable next hub, subject to:
- Zone capacity (`max_drones`) and connection capacity (`max_link_capacity`)
- Zone type movement costs (restricted zones cost 2 turns, placing the drone in a `TRANSITING` state on the connection for one intermediate turn)

Paths are cached and only rescored on conflict, keeping per-turn cost low on most maps.

### Optional: look-ahead for restricted zones (`-r`)

When `-r <depth>` is passed (1–10), the scheduler runs a recursive look-ahead before committing a drone to a restricted zone entry. It checks whether the destination hub will have available capacity when the drone arrives on turn 2, by counting incoming drones on adjacent connections and estimating outbound capacity through a recursive call to `get_next_move`.

Historically this provided a meaningful turn-count improvement — it predated path rescoring, drone distance sorting, and the full refinement of `get_next_move`. As those mechanisms matured, the look-ahead became less impactful. On most maps, simply counting incoming drones at commit time is sufficient. It can still reduce move cost on dense restricted-zone maps.

The worst-case complexity is `O((E·N + N)^depth)` — nicknamed **the Astro** (a play on A\*, with the _astro_ nomical time complexity to match). Capped at depth 10, giving a hard ceiling of `O((E·N + N)^10)`. Use with caution on large maps.

### Challenger Maps — Mathematical Analysis

#### 01 — The Impossible Dream

This map was designed as a stress test with no expectation of an optimal solution. Through analysis of its structure, a hard mathematical lower bound on the minimum number of turns can be derived.

**The two shortest paths (Dijkstra) from start to end are both length 19** — there is no shorter route through the graph regardless of drone count.

<br>
<p align="center">
  <img src="https://i.imgur.com/3piAsXq.png" height="400">
</p>
<br>
<p align="center"><em>Fig. 1 — The two shortest paths (Dijkstra distance 19) on 01_the_impossible_dream</em></p>

With 25 drones and a shortest path of 19, the theoretical minimum — assuming a perfect width-1 pipeline with no upstream stalling — would be:

```
min_turns = dijkstra_distance + (nb_drones - 1) = 19 + 24 = 43
```

The final stretch is the most visible proof of why 43 is a floor and not a target. A single entry point feeds into a chain of capacity-1 hubs, meaning only one drone can occupy each hub at a time. Every drone behind the leader must wait its turn — there is no parallelism possible in this corridor.

<br>
<p align="center">
  <img src="https://i.imgur.com/lkOHDoh.png" height="400">
</p>
<br>
<p align="center"><em>Fig. 2 — The final stretch of 01_the_impossible_dream: a single-entry, capacity-1 gauntlet that enforces a minimum pipeline drain time of 24 extra turns for 25 drones</em></p>

It is worth noting that **the final stretch is not necessarily the only bottleneck**. The earlier gate_hell chain (5 capacity-1 hubs in series) and the micro_gate corridor impose the same kind of constraint upstream. Any one of these segments alone is sufficient to prove that 43 turns is the mathematical best case — and in practice, upstream stalling makes the true optimum even harder to reach.

---

## Visual Representation

The UI is built with **Python Arcade** — chosen on Claude's recommendation based on the feature set required (sprite rendering, event-driven input, GUI panels, and audio) — and is fully **S.T.A.L.K.E.R.-themed** — zone colors, icons, and atmosphere are all inspired by the game series.

### Usage

<br>
<p align="center">
  <img src="https://i.imgur.com/xtUX2uv.png" height="400">
</p>
<br>
<p align="center"><em>Example of a Drone info Panel aswell as the Hub info Panel.</em></p>

The UI is fully interactible, you may `LEFT CLICK` on hubs to see their current occupants, capacity etc. The same is possible for connections.
You can also select a Drone from a hubs current occupants to display its stats.

Replay Speed controls are available in the main menu, aswell as sound controls.

| Key | Action |
|-----|--------|
| `Home` or `Insert` | Open coach panel |
| `NUM1` | Open main menu (open by default on launch) |
| `SPACE` | Toggle playback |
| `RIGHT CLICK` | Drag to change view |
| `Mouse Scroll Wheel` | Zoom Control |
| `ESC`| Closes the replay window |

### Features

- **Graph visualisation** — the full hub/connection graph is rendered with zone colors and drone positions updated every turn; supports all Arcade named colors (1000+) defined in map files
- **Giving the Drones Character** — At UI initialization each drone gets a random profile picture and 'tool-tip' giving them a personality !
- **Playback controls** — pause and speed controls; note that stepping back is not supported, restart the program to replay
- **Cross-project replay** — the UI can parse and visualize simulation outputs from **other students' Fly-In implementations**, not just this one
- **Move rating** — each opponent move is evaluated against this project's own algorithm choice for that position, rating a move per turn and displaying a score icon above the drone (see Fig. 3)
- **Cheat detection** — the visualizer validates every move against the map rules (capacity, zone types, connection limits) and flags violations
- **Coach** — a themed commentator reacts to each player move in real time with voiced lines, and delivers a final verdict at the end of the simulation based on overall solution quality
- **End-of-simulation popup** — displays final stats: total turns, drones delivered, and move quality breakdown

<br>
<p align="center">
  <img src="https://i.imgur.com/ZnqVF3k.png" height="400">
</p>
<br>
<p align="center"><em>Fig. 3 — The move rating icons and their meaning. </em></p>

The UI was intentionally split into multiple focused modules (rendering, input handling, state management) to keep concerns separated and the code maintainable. All sprites, voicelines, coach responses, and themed assets are centralized in [themes.py](srcs/user_interface/themes.py), making full UI re-skinning straightforward.

### Known issues

- **WSL2 audio crash** — music and coach voicelines playing simultaneously can eventually cause a crash due to WSL2 audio driver limitations. The program is stable on 42 school PCs where audio drivers are fully supported. On WSL2, pyglet's raw `pulse` backend can deadlock the render thread against its own worker thread when swapping sounds rapidly; switching pyglet's audio driver to `openal` (see [sim.py](srcs/sim.py)) resolves this and is the recommended driver for sound playback under WSL2.

---

## Development Timeline

### Parsing — ~1 week

Parsing took the longest of any single module relative to its scope. The custom error handler (originally written for `A-Maze-Ing` and refactored here to handle structured error accumulation rather than immediate exits) added significant surface area. The bulk of the time went into edge case paranoia: duplicate connections, invalid zone types, malformed metadata blocks, missing required fields — every conceivable bad input needed a clear, line-specific error message. The end result is arguably the most professional part of the project: strict pydantic validation, rich progress bars during map loading, and errors that tell you exactly what went wrong and where.

### Mapping — ~2 days

Mapping came together quickly. Special thanks to **vgoemar**, who shared his mapping structure early on — having a rough idea of which graph helpers would be needed (connection traversal, occupant tracking, hub state) let me skip a lot of the initial design fumbling and focus on implementation.

### Algorithm — ~3 days

The algorithm started deceptively well. Day 1 produced almost-too-good-to-be-true results thanks to the look-ahead + greedy Dijkstra combination. Then edge cases arrived: connection capacity was being silently ignored, which counted as cheating. This forced a full refinement pass and the addition of the `am_i_cheating` method on the `Drone` instance to catch violations before they were committed. Shortly after, calculating the actual time complexity of the look-ahead made it clear it had been carrying early results more by brute force than by elegance — it was quickly demoted to an opt-in flag and the algorithm was rebuilt to be correct first.

### UI — ~1.5 weeks

The UI was by far the largest time sink. Contributing factors:
- First time using Arcade, with no prior experience of its event/view model
- Had not built a UI in a significant amount of time
- Consistent preference for trial-and-error over documentation (a feature, not a bug)
- Performance issues discovered late: hub label text was using poorly-batched `arcade.Text` objects that spammed terminal warnings — which were ignored for too long
- The entire UI started as a single file and required a full structural refactor

Originally the plan included multiple swappable theme packs. That was cut. The S.T.A.L.K.E.R. theme stayed, everything else was scoped out.

---

## Resources

| Resource | Description |
|----------|-------------|
| [W3Schools — Dijkstra's Algorithm](https://www.w3schools.com/dsa/dsa_algo_graphs_dijkstra.php) | Reference for Dijkstra implementation and graph traversal |
| [Arcade — Global Arcade Usage](https://api.arcade.academy/en/) | Used for reference when implementing UI |
| [Arcade — Scroll Area Example](https://api.arcade.academy/en/3.0.1/example_code/gui_exp_scroll_area.html) | Used for scrollable UI panels in the visualizer |
| [Custom Args in Makefile](https://dev.to/taqkarim/custom-args-in-makefile-3mof) | Reference for passing arguments to make targets |
| [argsparse Module Tutorial — Tshepang Mbambo](https://docs.python.org/3/howto/argparse.html)| Argsparse tutorial |
| [heapq Module introduction](https://www.w3schools.com/python/ref_module_heapq.asp)| Heapq Introduction, mostly resolved through peer-to-peer though. |
| [Excellidraw Whiteboard](https://excalidraw.com/)| Drawing Dijkstra and general algo demos. |
| [Canva](https://www.canva.com/) | Formatting and creating images for this README ! |

### AI Usage

Claude (claude.ai) was used throughout the project in the following ways:

- **As a talking board** — discussing code behaviour and design choices, particularly for parts of the algorithm that were uncertain
- **Code review** — going over specific sections of code to catch logic errors and edge cases
- **README** — this file was written in a question-and-answer format with Claude then refactored afterwards.
- **UI refactoring** — at one point the entire UI was contained in a single file; Claude assisted in splitting it into separate focused modules. All moved code was reviewed.
- **Arcade library questions** — the Arcade documentation can be inconsistent and at times outright outdated; Claude was used as a faster reference when the docs were unclear or contradictory
- **Docstrings were written by hand** — deliberately, to force a re-read of every function and class. This process caught several instances of dead code that were subsequently removed
