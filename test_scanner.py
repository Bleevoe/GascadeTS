"""Regression checks using synthetic log events; no Warframe installation needed."""

import http.client
import itertools
import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import HTTPServer

from cascade_parser import CascadeState, TILES, detect_tiles
from web_scanner import LogTail, WebHandler, WebScanner


START = "/Lotus/Levels/Proc/Zariman/ZarimanDirectionalSurvival generating layout with segments"
LOADED = "Level loader: LS_POST_CREATE -> LS_COMPLETE"
RUNNING = "Zariman Survival (Void Cascade): State Change: ENDLESS"
ORBITER = "/Lotus/Levels/Proc/PlayerShip generating layout with segments"

# Independent expected asset/count fixtures, from the room source mappings.
ROOMS = (
    ("ShuttleBay", "hangar", 5), ("Park", "park", 4),
    ("ParkB", "serenity", 4), ("ParkC", "roost", 4),
    ("School", "schoolyard", 4), ("CellBlockA", "brig", 3),
    ("Hydroponics", "garden", 3), ("CargoBay", "cargo", 3),
    ("LivingQuarters", "ramp", 3), ("IndoctrinationHall", "hall", 3),
    ("Amphitheatre", "theatre", 3), ("LunaroCourt", "lunaro", 3),
)


def room(asset):
    return "[Int{}Backdrop]".format(asset)


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.state = CascadeState()
        self.state.feed_line(START)

    def test_all_twelve_room_mappings_and_both_log_forms(self):
        for asset, key, count in ROOMS:
            for line in (room(asset), "Layer /Lotus/Levels/Zariman/Int{}.level".format(asset)):
                with self.subTest(asset=asset, line=line):
                    found = detect_tiles(line)
                    self.assertEqual([(t.id, t.exolizers) for t in found], [(key, count)])
        self.assertEqual(len(TILES), 12)

    def test_all_220_three_room_combinations(self):
        combinations = list(itertools.combinations(ROOMS, 3))
        self.assertEqual(len(combinations), 220)
        for combination in combinations:
            with self.subTest(rooms=combination):
                state = CascadeState()
                state.feed_line(START)
                # Reverse order, repeat entries and mix both supported log forms.
                for asset, key, count in reversed(combination):
                    state.feed_line(room(asset))
                    state.feed_line("Layer /Lotus/Levels/Zariman/Int{}".format(asset))
                data = state.snapshot()
                self.assertEqual(data["total_exolizers"], sum(row[2] for row in combination))
                self.assertEqual(data["detected_rooms"], 3)
                self.assertTrue(data["complete"])

    def test_park_variants_are_not_prefix_matches(self):
        self.state.feed_line("[IntParkBBackdrop] [IntParkCBackdrop]")
        self.assertEqual(self.state.snapshot()["tiles_found"], ["serenity", "roost"])

    def test_unrelated_or_extended_identifiers_are_ignored(self):
        self.assertEqual(detect_tiles("NotIntParkBackdrop IntParkBench IntParkBBackdropExtra IntSchoolBus"), ())
        self.assertEqual(detect_tiles("[IntUnknownBackdrop]"), ())

    def test_case_insensitive_identifiers(self):
        self.assertEqual(detect_tiles("[intshuttlebaybackdrop]")[0].id, "hangar")

    def test_partial_total_is_unknown(self):
        self.state.feed_line(room("ShuttleBay"))
        self.state.feed_line(room("Park"))
        data = self.state.snapshot()
        self.assertEqual(data["known_subtotal"], 9)
        self.assertIsNone(data["total_exolizers"])
        self.assertFalse(data["complete"])

    def test_no_markers_after_loading_is_not_zero_exolizers(self):
        self.state.feed_line(LOADED)
        data = self.state.snapshot()
        self.assertIsNone(data["total_exolizers"])
        self.assertIn("No room markers", data["status"])

    def test_preloaded_assets_outside_cascade_do_not_count(self):
        state = CascadeState()
        state.feed_line(room("ShuttleBay"))
        self.assertEqual(state.snapshot()["tiles_found"], [])

    def test_each_reroll_resets_rooms_and_increments_attempt(self):
        self.state.feed_line(room("ShuttleBay"))
        self.state.feed_line(START)
        data = self.state.snapshot()
        self.assertEqual(data["attempts"], 2)
        self.assertEqual(data["tiles_found"], [])
        self.assertIsNone(data["total_exolizers"])

    def test_return_to_orbiter_clears_previous_result(self):
        self.state.feed_line(room("ShuttleBay"))
        self.state.feed_line(ORBITER)
        self.state.feed_line(room("Park"))
        self.assertEqual(self.state.snapshot()["tiles_found"], [])
        self.state.feed_line(START)
        self.assertEqual(self.state.snapshot()["attempts"], 2)

    def test_results_persist_but_new_assets_are_ignored_during_mission(self):
        for asset in ("ShuttleBay", "ParkC", "School"):
            self.state.feed_line(room(asset))
        self.state.feed_line(RUNNING)
        self.state.feed_line(room("CargoBay"))
        self.assertEqual(self.state.snapshot()["total_exolizers"], 13)

    def test_late_markers_after_replica_init_are_accepted(self):
        self.state.feed_line("ReplicaInit complete")
        self.state.feed_line(room("School"))
        self.assertEqual(self.state.snapshot()["tiles_found"], ["schoolyard"])

    def test_four_detected_rooms_are_ambiguous(self):
        for asset in ("ShuttleBay", "Park", "ParkB", "School"):
            self.state.feed_line(room(asset))
        data = self.state.snapshot()
        self.assertIsNone(data["total_exolizers"])
        self.assertFalse(data["complete"])
        self.assertIn("uncertain", data["status"])

    def test_log_restart_discards_stale_map(self):
        self.state.feed_line(room("ParkC"))
        self.state.reset_log()
        self.assertEqual(self.state.snapshot()["tiles_found"], [])
        self.assertIsNone(self.state.snapshot()["total_exolizers"])


class LogTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "EE.log"

    def test_default_skips_existing_session(self):
        self.path.write_bytes((START + "\n").encode())
        tail = LogTail(self.path)
        self.assertEqual(tail.read_available(), (False, []))

    def test_replay_reads_existing_log(self):
        self.path.write_bytes((START + "\n").encode())
        self.assertEqual(LogTail(self.path, True).read_available(), (False, [START]))

    def test_partial_lines_and_split_utf8_wait_until_complete(self):
        self.path.write_bytes(b"")
        tail = LogTail(self.path)
        tail.read_available()
        with self.path.open("ab") as logfile:
            logfile.write("Serenit".encode() + b"\xc3")
        self.assertEqual(tail.read_available(), (False, []))
        with self.path.open("ab") as logfile:
            logfile.write(b"\xa9\r\n")
        self.assertEqual(tail.read_available(), (False, ["Serenit\u00e9"]))

    def test_truncation_resets_read_position(self):
        self.path.write_bytes(b"old session\n" * 10)
        tail = LogTail(self.path)
        tail.read_available()
        self.path.write_bytes(b"new session\n")
        self.assertEqual(tail.read_available(), (True, ["new session"]))

    def test_overwritten_larger_log_is_also_detected(self):
        self.path.write_bytes(b"old header\n" * 10)
        tail = LogTail(self.path)
        tail.read_available()
        self.path.write_bytes(b"new header\n" * 20)
        restarted, lines = tail.read_available()
        self.assertTrue(restarted)
        self.assertEqual(len(lines), 20)

    def test_file_replacement_resets_read_position(self):
        self.path.write_bytes(b"old\n")
        tail = LogTail(self.path)
        tail.read_available()
        replacement = self.path.with_suffix(".new")
        replacement.write_bytes(b"replacement\n")
        replacement.replace(self.path)
        self.assertEqual(tail.read_available(), (True, ["replacement"]))

    def test_scanner_replays_then_tracks_an_aborted_reroll(self):
        self.path.write_text(START + "\n" + room("ParkC") + "\n", encoding="utf-8")
        scanner = WebScanner(self.path, from_start=True)
        scanner.poll_once()
        self.assertEqual(scanner.snapshot()["tiles_found"], ["roost"])
        with self.path.open("a", encoding="utf-8") as logfile:
            logfile.write(ORBITER + "\n" + START + "\n")
            for asset in ("ShuttleBay", "School", "CargoBay"):
                logfile.write(room(asset) + "\n")
        scanner.poll_once()
        self.assertEqual(scanner.snapshot()["attempts"], 2)
        self.assertEqual(scanner.snapshot()["total_exolizers"], 12)


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.scanner = WebScanner("unused-for-http-tests")
        self.server = HTTPServer(("127.0.0.1", 0), WebHandler)
        self.server.scanner = self.scanner
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()
        self.addCleanup(self.close_server)

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.worker.join(timeout=2)

    def get(self, path):
        connection = http.client.HTTPConnection(*self.server.server_address, timeout=3)
        try:
            connection.request("GET", path)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_browser_page_is_served(self):
        status, headers, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn(b"All 12 Exolizer rooms", body)

    def test_status_api_includes_all_rooms_and_safe_unknown_total(self):
        status, headers, body = self.get("/api/status?nocache=1")
        data = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(len(data["tiles"]), 12)
        self.assertIsNone(data["total_exolizers"])

    def test_status_api_returns_total_after_three_rooms(self):
        with self.scanner.lock:
            self.scanner.state.feed_line(START)
            for asset in ("ShuttleBay", "School", "ParkC"):
                self.scanner.state.feed_line(room(asset))
        status, headers, body = self.get("/api/status")
        self.assertEqual(json.loads(body)["total_exolizers"], 13)

    def test_unknown_http_path_is_not_served(self):
        self.assertEqual(self.get("/EE.log")[0], 404)


if __name__ == "__main__":
    unittest.main()
