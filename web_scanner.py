#!/usr/bin/env python3
"""Read Warframe's EE.log and display Cascade room counts in a browser."""

import argparse
import json
import os
import platform
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit

from cascade_parser import CascadeState

def find_ee_log():
    """
    Auto-detect the EE.log file location across different platforms.
    Returns the path if found, None otherwise.
    """
    system = platform.system()
    possible_paths = []
    
    # Windows paths
    if system == 'Windows':
        localappdata = os.getenv('LOCALAPPDATA')
        if localappdata:
            possible_paths.append(os.path.join(localappdata, 'Warframe', 'EE.log'))
        # Also check common user profile location
        username = os.getenv('USERNAME')
        if username:
            possible_paths.append(os.path.join('C:', 'Users', username, 'AppData', 'Local', 'Warframe', 'EE.log'))
    
    # Linux paths (Steam/Proton)
    elif system == 'Linux':
        # Common Steam library locations
        home = os.path.expanduser('~')
        steam_paths = [
            os.path.join(home, '.steam', 'steam', 'steamapps', 'compatdata', '230410', 'pfx', 'drive_c', 'users', 'steamuser', 'AppData', 'Local', 'Warframe', 'EE.log'),
            os.path.join(home, '.local', 'share', 'Steam', 'steamapps', 'compatdata', '230410', 'pfx', 'drive_c', 'users', 'steamuser', 'AppData', 'Local', 'Warframe', 'EE.log'),
        ]
        
        # Check for Steam library folders
        steam_lib_paths = [
            os.path.join(home, '.steam', 'steam', 'steamapps'),
            os.path.join(home, '.local', 'share', 'Steam', 'steamapps'),
        ]
        
        # Look for SteamLibrary folders
        for steam_lib in steam_lib_paths:
            if os.path.isdir(steam_lib):
                parent = os.path.dirname(steam_lib)
                # Check parent directory for SteamLibrary folders
                if os.path.isdir(parent):
                    for item in os.listdir(parent):
                        if 'SteamLibrary' in item or 'steamapps' in item:
                            lib_path = os.path.join(parent, item) if 'SteamLibrary' in item else parent
                            compat_path = os.path.join(lib_path, 'steamapps', 'compatdata', '230410', 'pfx', 'drive_c', 'users', 'steamuser', 'AppData', 'Local', 'Warframe', 'EE.log')
                            if os.path.isfile(compat_path):
                                possible_paths.append(compat_path)
        
        possible_paths.extend(steam_paths)
    
    # macOS paths
    elif system == 'Darwin':
        home = os.path.expanduser('~')
        possible_paths.append(os.path.join(home, 'Library', 'Application Support', 'Warframe', 'EE.log'))
    
    # Check all possible paths
    for path in possible_paths:
        if os.path.isfile(path):
            return path
    
    # If not found in default locations, try searching common directories
    print("🔍 EE.log not found in default locations, searching...")
    search_dirs = []
    
    if system == 'Windows':
        localappdata = os.getenv('LOCALAPPDATA')
        if localappdata:
            search_dirs.append(os.path.dirname(localappdata))  # Search in AppData parent
        search_dirs.append(os.path.join('C:', 'Users'))
    elif system == 'Linux':
        home = os.path.expanduser('~')
        search_dirs.append(os.path.join(home, '.steam'))
        search_dirs.append(os.path.join(home, '.local', 'share', 'Steam'))
        # Also search in common mount points
        if os.path.isdir('/mnt'):
            for item in os.listdir('/mnt'):
                mnt_path = os.path.join('/mnt', item)
                if os.path.isdir(mnt_path):
                    search_dirs.append(mnt_path)
    elif system == 'Darwin':
        home = os.path.expanduser('~')
        search_dirs.append(os.path.join(home, 'Library', 'Application Support'))
    
    # Search for EE.log in these directories (limit depth to avoid long searches)
    for search_dir in search_dirs:
        if not os.path.isdir(search_dir):
            continue
        try:
            for root, dirs, files in os.walk(search_dir):
                # Limit search depth to 10 levels to avoid very long searches
                depth = root[len(search_dir):].count(os.sep)
                if depth > 10:
                    dirs[:] = []  # Don't recurse deeper
                    continue
                
                if 'EE.log' in files:
                    found_path = os.path.join(root, 'EE.log')
                    # Verify it's in a Warframe directory
                    if 'Warframe' in found_path:
                        print(f"✅ Found EE.log at: {found_path}")
                        return found_path
        except (PermissionError, OSError):
            continue  # Skip directories we can't access
    
    return None


class LogTail:
    """Follow appended complete lines, noticing log truncation or replacement."""

    def __init__(self, path, from_start=False):
        self.path = Path(path)
        self.from_start = from_start
        self.position = None
        self.identity = None
        self.prefix = b""
        self.buffer = b""

    def read_available(self):
        with self.path.open("rb") as logfile:
            stat = os.fstat(logfile.fileno())
            identity = (stat.st_dev, stat.st_ino)
            prefix = logfile.read(64)
            restarted = self.position is not None and (
                identity != self.identity
                or stat.st_size < self.position
                or (len(self.prefix) == 64 and prefix != self.prefix)
            )
            if self.position is None:
                self.position = 0 if self.from_start else stat.st_size
            elif restarted:
                self.position = 0
                self.buffer = b""
            self.identity = identity
            self.prefix = prefix
            logfile.seek(self.position)
            self.buffer += logfile.read()
            self.position = logfile.tell()

        parts = self.buffer.split(b"\n")
        self.buffer = parts.pop()
        return restarted, [
            part.rstrip(b"\r").decode("utf-8", errors="replace") for part in parts
        ]


class WebScanner:
    def __init__(self, path, from_start=False):
        self.path = Path(path)
        self.tail = LogTail(self.path, from_start)
        self.state = CascadeState()
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.error = None

    def snapshot(self):
        with self.lock:
            data = self.state.snapshot()
            if self.error:
                data.update(status=self.error, status_color="red",
                            mission_status="Waiting for log")
            return data

    def poll_once(self):
        restarted, lines = self.tail.read_available()
        with self.lock:
            self.error = None
            if restarted:
                self.state.reset_log()
            changed = restarted
            for line in lines:
                changed = self.state.feed_line(line) or changed
            return changed

    def track_tiles(self):
        print("Monitoring EE.log read-only; start a new Cascade to scan its map.")
        while not self.stop_event.is_set():
            try:
                if self.poll_once():
                    data = self.snapshot()
                    print("[Attempt {}] {}".format(data["attempts"], data["status"]))
            except OSError as exc:
                message = "Cannot read EE.log; waiting for the file to become available."
                with self.lock:
                    if self.error != message:
                        print("{} ({})".format(message, exc))
                    self.error = message
            self.stop_event.wait(0.1)


class WebHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/":
            body = Path(__file__).with_name("index.html").read_bytes()
            content_type = "text/html; charset=utf-8"
        elif path == "/api/status":
            body = json.dumps(self.server.scanner.snapshot()).encode("utf-8")
            content_type = "application/json; charset=utf-8"
        else:
            self.send_error(404)
            return

        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        # The browser polls twice a second; avoid filling the terminal with GETs.
        pass


def make_argument_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, help="Explicit path to Warframe's EE.log")
    history = parser.add_mutually_exclusive_group()
    history.add_argument("--from-start", dest="from_start", action="store_true",
                         help="Recover the current map from the existing log (default)")
    history.add_argument("--new-missions-only", dest="from_start", action="store_false",
                         help="Ignore existing log entries; wait for the next mission")
    parser.set_defaults(from_start=True)
    parser.add_argument("--host", default="0.0.0.0",
                        help="HTTP bind address (default: all network interfaces)")
    parser.add_argument("--port", type=int, default=9000)
    return parser


def main():
    parser = make_argument_parser()
    args = parser.parse_args()
    path = args.log or find_ee_log()
    if not path:
        parser.error("EE.log was not found. Run Warframe first, or pass --log PATH.")
    if not Path(path).is_file():
        parser.error("EE.log does not exist: {}".format(path))
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535.")

    scanner = WebScanner(path, args.from_start)
    try:
        server = HTTPServer((args.host, args.port), WebHandler)
    except OSError as exc:
        parser.error("Cannot start the web server: {}".format(exc))
    server.scanner = scanner
    worker = threading.Thread(target=scanner.track_tiles, daemon=True)
    worker.start()
    print("Cascade Tile Scanner: http://localhost:{}".format(args.port))
    print("Log: {}".format(path))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping scanner.")
    finally:
        scanner.stop_event.set()
        server.server_close()
        worker.join(timeout=2)


if __name__ == "__main__":
    main()

