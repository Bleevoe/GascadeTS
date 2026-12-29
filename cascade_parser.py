"""Read-only recognition of Zariman Void Cascade rooms in Warframe's EE.log."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Tile:
    id: str
    name: str
    full_name: str
    exolizers: int
    asset: str


# Asset names: eSolcan/Warframe-InspectorGadget, staticStrings.py.
# Counts/names: SabreWalrus's Void Cascade Mission Guide, room appendix.
# A game's log must actually expose these identifiers for detection to work.
TILES = (
    Tile("hangar", "Hangar", "Docking Bay", 5, "ShuttleBay"),
    Tile("park", "Park", "Albrecht Park", 4, "Park"),
    Tile("serenity", "Serenity", "Serenity Levels", 4, "ParkB"),
    Tile("roost", "Roost", "Angel Roost", 4, "ParkC"),
    Tile("schoolyard", "Schoolyard", "Schoolyard", 4, "School"),
    Tile("brig", "Brig", "Brig", 3, "CellBlockA"),
    Tile("garden", "Garden", "Agri-Zone", 3, "Hydroponics"),
    Tile("cargo", "Cargo", "Cargo Bay", 3, "CargoBay"),
    # Keep upstream's 'ramp' ID for compatibility; the room is Habitat.
    Tile("ramp", "Habitat (Ramp)", "Habitation Zone", 3, "LivingQuarters"),
    Tile("hall", "Hall", "Hall of Legems", 3, "IndoctrinationHall"),
    Tile("theatre", "Theatre", "Amphitheatre", 3, "Amphitheatre"),
    Tile("lunaro", "Lunaro", "Lunaro Court", 3, "LunaroCourt"),
)
TILE_BY_ID = {tile.id: tile for tile in TILES}
TILE_BY_ASSET = {tile.asset.lower(): tile for tile in TILES}
EXPECTED_ROOMS = 3

# Exact identifier boundaries prevent Park matching ParkB/ParkC or unrelated
# names such as IntParkBench. Accept both [IntParkBackdrop] and old room paths
# such as /Lotus/Levels/Zariman/IntPark.level.
_ASSETS = "|".join(re.escape(asset) for asset in sorted(TILE_BY_ASSET, key=len, reverse=True))
ROOM_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])Int(?P<asset>" + _ASSETS
    + r")(?:Backdrop)?(?![A-Za-z0-9_])", re.IGNORECASE
)
START_PATTERN = re.compile(
    r"/Lotus/Levels/Proc/Zariman/ZarimanDirectionalSurvival\s+generating layout",
    re.IGNORECASE,
)
CASCADE_LEVEL = "/Lotus/Levels/Proc/Zariman/ZarimanDirectionalSurvival"
# Current logs use OpenLevel when launching from the Orbiter, and SetLevel
# with a generated .lp instance when streaming a mission from the Chrysalith.
LEVEL_EVENT_PATTERN = re.compile(
    r"(?P<event>FrameworkCmd::OpenLevel|RegionMgrImpl::SetLevel)"
    r"\s+(?:-\s+)?(?P<level>/Lotus/Levels/[^\s,)]+)", re.IGNORECASE
)
OTHER_LAYOUT_PATTERN = re.compile(r"/Lotus/Levels/Proc/\S+\s+generating layout", re.IGNORECASE)
LOAD_COMPLETE_MARKERS = ("ReplicaInit complete", "Level loader: LS_POST_CREATE -> LS_COMPLETE")
MISSION_RUNNING_MARKERS = (
    "Zariman Survival (Void Cascade): State Change: ENDLESS",
    "ZarimanSurvivalMission.lua: ModeState = 4",
    "ZarimanSurvivalMission.lua: Cleansing SurvivalLifeSupportPillarCorruptible",
)


def detect_tiles(line):
    """Return distinct room types in a log line, in their first observed order."""
    found = {}
    for match in ROOM_PATTERN.finditer(line):
        tile = TILE_BY_ASSET[match.group("asset").lower()]
        found[tile.id] = tile
    return tuple(found.values())


class CascadeState:
    """One current map; no game access, I/O or background threads."""

    def __init__(self):
        self.attempts = 0
        self.phase = "waiting"
        self.found = {}
        self.log_restarted = False
        self.level_instance = None
        self.awaiting_instance = False
        self.modern_loading = False

    def reset_log(self):
        self.phase = "waiting"
        self.found.clear()
        self.log_restarted = True
        self.level_instance = None
        self.awaiting_instance = False
        self.modern_loading = False

    def begin_map(self, level_instance=None, awaiting_instance=False, modern=False):
        self.attempts += 1
        self.phase = "loading"
        self.found.clear()
        self.log_restarted = False
        self.level_instance = level_instance
        self.awaiting_instance = awaiting_instance
        self.modern_loading = modern

    def leave_map(self):
        changed = self.phase != "waiting" or bool(self.found)
        self.phase = "waiting"
        self.found.clear()
        self.level_instance = None
        self.awaiting_instance = False
        self.modern_loading = False
        return changed

    def feed_line(self, line):
        """Consume a line and return whether the public state changed."""
        event = LEVEL_EVENT_PATTERN.search(line)
        if event:
            level = event.group("level")
            is_cascade = (level.lower() == CASCADE_LEVEL.lower()
                          or level.lower().startswith(CASCADE_LEVEL.lower() + "/"))
            if not is_cascade:
                # SetLevel also loads the landing-craft cinematic, portrait
                # scenes and other sublevels while the main mission loads.
                # Only a different procedural mission/hub ends this scan.
                if level.lower().startswith("/lotus/levels/proc/"):
                    return self.leave_map()
                return False
            if event.group("event").lower() == "frameworkcmd::openlevel":
                self.begin_map(awaiting_instance=True, modern=True)
                return True
            if self.awaiting_instance and self.phase in ("loading", "ready"):
                # SetLevel identifies the map whose OpenLevel was just logged.
                # Do not count it twice or discard rooms already encountered.
                self.level_instance = level
                self.awaiting_instance = False
                return False
            if level == self.level_instance:
                return False
            self.begin_map(level_instance=level, modern=True)
            return True

        if START_PATTERN.search(line):
            # Retain old-log support without double-counting a current-style
            # OpenLevel/SetLevel plus a legacy layout announcement.
            if self.modern_loading and self.phase in ("loading", "ready"):
                return False
            self.begin_map()
            return True

        if OTHER_LAYOUT_PATTERN.search(line):
            return self.leave_map()

        # Ignore assets from other missions, and freeze this map's result once
        # its objective starts. Keep results visible until the next map loads.
        if self.phase not in ("loading", "ready"):
            return False

        changed = False
        for tile in detect_tiles(line):
            if tile.id not in self.found:
                self.found[tile.id] = tile
                changed = True

        if any(marker in line for marker in LOAD_COMPLETE_MARKERS):
            changed = changed or self.phase != "ready"
            self.phase = "ready"

        if any(marker in line for marker in MISSION_RUNNING_MARKERS):
            self.phase = "running"
            changed = True
        return changed

    def snapshot(self):
        count = len(self.found)
        subtotal = sum(tile.exolizers for tile in self.found.values())
        total = subtotal if count == EXPECTED_ROOMS else None
        names = " + ".join(tile.name for tile in self.found.values())

        if self.phase == "waiting":
            status = "Log restarted; awaiting next Cascade..." if self.log_restarted else "Awaiting Cascade..."
            color = "gray"
        elif count > EXPECTED_ROOMS:
            status = "More than 3 room types observed; map total is uncertain"
            color = "red"
        elif total is not None:
            status = "{} Exolizers: {}".format(total, names)
            color = "green" if total >= 12 else "yellow"
        elif count:
            status = "{}/3 rooms detected; {} Exolizers known so far".format(count, subtotal)
            color = "yellow"
        elif self.phase == "loading":
            status = "Loading map; looking for room markers..."
            color = "blue"
        else:
            status = "No room markers found; this game build may hide them"
            color = "red"

        return {
            "status": status,
            "status_color": color,
            "mission_status": {"waiting": "Awaiting mission", "loading": "Loading map", "ready": "Map loaded", "running": "Mission active"}[self.phase],
            "attempts": self.attempts,
            "tiles_found": list(self.found),
            "tiles": [
                {"id": tile.id, "name": tile.name, "full_name": tile.full_name,
                 "exolizers": tile.exolizers, "found": tile.id in self.found}
                for tile in TILES
            ],
            "detected_rooms": count,
            "expected_rooms": EXPECTED_ROOMS,
            "known_subtotal": subtotal,
            "total_exolizers": total,
            "complete": total is not None,
        }
