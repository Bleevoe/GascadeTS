"""Local Windows launcher; uses the fork without changing its source files."""

import argparse
import json
import os
from pathlib import Path
import runpy
import sys
import threading
import urllib.request
import webbrowser


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Use the bundled synthetic map")
    parser.add_argument("--no-browser", action="store_true", help="Check the server without opening a browser")
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    port = 9001 if args.demo else 9000
    url = "http://127.0.0.1:{}".format(port)
    # USERPROFILE addresses the real user's log even when launched from a
    # packaged app with a sandbox-specific LOCALAPPDATA environment variable.
    profile = Path(os.environ.get("USERPROFILE", str(Path.home())))
    log = folder / "demo-EE.log" if args.demo else profile / "AppData/Local/Warframe/EE.log"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def server_ready():
        try:
            with opener.open(url + "/api/status", timeout=0.5) as response:
                data = json.load(response)
            return data.get("expected_rooms") == 3 and len(data.get("tiles", [])) == 12
        except (OSError, ValueError):
            return False

    def open_browser():
        try:
            webbrowser.open(url, new=2)
        except OSError:
            print("Open {} in your regular browser.".format(url))

    if server_ready():
        print("GascadeTS is already running at {}".format(url))
        if not args.no_browser:
            open_browser()
        return

    stopped = threading.Event()

    def open_when_ready():
        for attempt in range(40):
            if stopped.wait(0.25):
                return
            if server_ready():
                open_browser()
                return

    print("DEMO: synthetic 13-Exolizer map" if args.demo else "LIVE: waiting for your next Zariman Cascade")
    print("Close this window or press Ctrl+C to stop the scanner.")
    if not args.no_browser:
        threading.Thread(target=open_when_ready, daemon=True).start()
    sys.argv = [str(folder / "web_scanner.py"), "--log", str(log),
                "--host", "127.0.0.1", "--port", str(port)]
    if args.demo:
        sys.argv.append("--from-start")
    try:
        runpy.run_path(str(folder / "web_scanner.py"), run_name="__main__")
    finally:
        stopped.set()


if __name__ == "__main__":
    main()
