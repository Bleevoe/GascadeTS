# GascadeTS — complete Cascade room counts

A read-only EE.log scanner for **Zariman Void Cascade**. This fork of
[Spacii-AN/GascadeTS](https://github.com/Spacii-AN/GascadeTS) recognizes all 12
known Exolizer room identifiers and calculates the map's total spawn points.

## What appears in the browser

- All 12 rooms, their spawn-point counts, and whether each was detected.
- A large **exact total** once three distinct rooms are identified.
- A clearly labelled known subtotal while fewer than three rooms are known.
- An uncertainty message instead of a misleading sum if more than three room
  types are observed.
- Fresh detections and an incremented attempt counter for every reroll.
- A red warning on the Amphitheatre (Theatre) card and in the total summary
  whenever that undesirable room is detected, including incomplete scans.

For example: Hangar + Park + Serenity = **13**; Hangar + Roost + Cargo = **12**.
Room order does not affect the total. These are spawn points across the map,
not the number of Exolizers active simultaneously.

## Run

Requires **Python 3.7 or newer**. The scanner uses only Python's standard
library; no third-party packages are needed.

1. Run Warframe once so it creates EE.log.
2. Extract/download the complete repository and open a terminal in its folder.
3. Start the scanner. It can recover a map already loaded in this game session:

   ```sh
   python web_scanner.py
   ```

   On Windows you can also run `launch.bat`. On Linux/macOS, use `python3` if
   that is your Python command.

4. Open **http://localhost:9000** in a browser.
5. Launch Zariman Void Cascade and watch the rooms and total appear.
6. Press Ctrl+C in the terminal to stop.

The scanner automatically looks for EE.log on Windows, Linux/Steam Proton, and
macOS. An explicit path is also supported:

```sh
python web_scanner.py --log "C:\\Users\\YourName\\AppData\\Local\\Warframe\\EE.log"
```

By default, existing log entries are replayed to recover the current map before
following new entries. To replay a saved log, use:

```sh
python web_scanner.py --log "saved-EE.log" --from-start
```

Use `--new-missions-only` if you explicitly want to ignore existing entries and
wait for the next mission. `--from-start` remains accepted for compatibility.

The existing network interface remains available at
`http://<your-computer-ip>:9000`. Use `--host 127.0.0.1` for local-only access,
or `--port 9001` to choose another port.

## Rooms

| Browser label | Room | Log identifier | Exolizer spawn points |
| --- | --- | --- | ---: |
| Hangar | Docking Bay | IntShuttleBay | 5 |
| Park | Albrecht Park | IntPark | 4 |
| Serenity | Serenity Levels | IntParkB | 4 |
| Roost | Angel Roost | IntParkC | 4 |
| Schoolyard | Schoolyard | IntSchool | 4 |
| Brig | Brig | IntCellBlockA | 3 |
| Garden | Agri-Zone | IntHydroponics | 3 |
| Cargo | Cargo Bay | IntCargoBay | 3 |
| Habitat (Ramp) | Habitation Zone | IntLivingQuarters | 3 |
| Hall | Hall of Legems | IntIndoctrinationHall | 3 |
| Theatre | Amphitheatre | IntAmphitheatre | 3 |
| Lunaro | Lunaro Court | IntLunaroCourt | 3 |

The parser accepts both backdrop identifiers such as `[IntParkBackdrop]`
and older room paths such as `/Lotus/Levels/Zariman/IntPark`. Repeated entries
do not count twice, and Park, ParkB and ParkC are matched separately.

Sources for names, identifiers and counts:

- [Original GascadeTS scanner](https://github.com/Spacii-AN/GascadeTS)
- [InspectorGadget's complete room mapping](https://github.com/eSolcan/Warframe-InspectorGadget/blob/main/staticStrings.py)
- [SabreWalrus's Void Cascade Mission Guide](https://docs.google.com/document/d/1JVx4BrHfKaGF39SS676Jla5h2qUIHV-q2wfIFCYGOlk/edit), room appendix

## Compatibility and incomplete scans

**Recognition of all 12 identifiers is implemented; availability of those
identifiers in every current game build is not established.** This fork cannot
recover room information that Warframe no longer writes to EE.log. It does not
read game memory, inject code, alter game files or automate gameplay.

The parser recognizes current `FrameworkCmd::OpenLevel` mission launches and
`RegionMgrImpl::SetLevel` streamed maps, as well as the older layout-generation
event. A mission launched from the Orbiter and streamed from the Chrysalith
both start a scan; duplicate events do not count twice. Landing-craft cinematics
and portrait sublevels do not reset it. It keeps accepting room markers through
loading, and freezes the result when the objective starts. Loading another
mission or hub clears the previous result; log truncation/replacement also
clears stale detections.

If the loaded map has no supported markers, the UI says so. With one or two
rooms detected, the final total stays unknown. Missing rooms are never assumed
to have three spawn points. The detection list is **not** a room-order map.

Scope: Zariman only; Fornax/Tau Cascade is not covered.

## Validation

```sh
python -m unittest -v
```

The standard-library tests cover current Orbiter/Chrysalith loading events,
cinematic sublevels, recovery of an already-loaded map, all 12 mappings,
all **220** distinct three-room combinations, duplicates, partial/ambiguous
scans, rerolls, mission transitions, split log writes, log replacement, and the
browser page/JSON API. Fixtures are synthetic log events; they are not proof
of compatibility with a particular live Warframe patch.

## Files

- `cascade_parser.py`: room catalogue and mission-scoped counting.
- `web_scanner.py`: read-only log following, path detection and HTTP server.
- `index.html`: browser display.
- `test_scanner.py`: automated regression checks.
- `launch.bat`: Windows launcher.

