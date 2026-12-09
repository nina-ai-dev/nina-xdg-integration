#!/usr/bin/python3
"""Her screen on a kiosk (nina-ui --kiosk) as the people at it meet it, in a session of its own (tests/run.sh: Xvfb at
1024x600 and a D-Bus session, the package installed). Stand-in: her panel (its token, her events: her state and the
radar's presence, its actions).

  1. fullscreen, and nothing closes it
  2. asleep, untouched, no one there: the screen goes black (--idle after its start)
  3. a touch on the black screen lights it and wakes her (her panel's wake, with its token); her page gets no touch;
     black again --idle after the touch, not before
  4. she wakes: the screen lights, and stays while she is awake; asleep again, black after --idle
  5. the radar sees someone come: the screen lights, and stays while they are there; they leave: black after --idle
  6. her panel started again (a new version): her page loaded anew
"""
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk  # noqa: E402

TOKEN = "e" * 64
PORT = 18780
IDLE = 3
seen, done = [], []  # her panel's requests (path, cookie); her actions (body, authorization)
cond = threading.Condition()
state = {"n": 0, "status": {"awake": False}, "evs": [], "drop": False}

PAGE = b"""<!doctype html><title>her panel</title><body style="margin:0;background:#fff;height:100vh">
<script>document.body.addEventListener('click', e => { if (e.target === document.body) fetch('/touched') })</script>
"""


def emit(status=None, ev=None):
    with cond:
        if status is not None:
            state["status"] = status
        if ev is not None:
            state["evs"].append(ev)
        state["n"] += 1
        cond.notify_all()


class Panel(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        done.append((self.rfile.read(n).decode(), self.headers.get("Authorization", "")))
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        cookie = self.headers.get("Cookie", "")
        seen.append((self.path, cookie))
        if self.path == "/api/events":
            if self.headers.get("Authorization") != "Bearer " + TOKEN:
                self.send_response(401)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            n, sent = -1, 0
            try:
                while True:
                    with cond:
                        cond.wait_for(lambda: state["n"] != n, timeout=1)
                        if state["drop"]:
                            state["drop"] = False
                            return  # her panel stops (a new version starting)
                        if state["n"] == n:
                            continue
                        n, st, evs = state["n"], state["status"], state["evs"][sent:]
                        sent += len(evs)
                    out = b"event: status\ndata: %s\n\n" % json.dumps(st).encode()
                    for e in evs:
                        out += b"event: ev\ndata: %s\n\n" % json.dumps(e).encode()
                    self.wfile.write(out)
                    self.wfile.flush()
            except OSError:
                return
        elif self.path == "/?token=" + TOKEN:
            self.send_response(303)
            self.send_header("Set-Cookie", "nina_panel=%s; Path=/; HttpOnly; SameSite=Strict" % TOKEN)
            self.send_header("Location", "/")
            self.end_headers()
        elif "nina_panel=" + TOKEN in cookie:
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(PAGE if self.path == "/" else b"ok")
        else:
            self.send_response(401)
            self.end_headers()

    def log_message(self, *_):
        pass


def wait(what, ok, secs=20):
    end = time.time() + secs
    while time.time() < end:
        if ok():
            return
        time.sleep(0.1)
    sys.exit("FAIL: %s" % what)


def wins(name):
    r = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", name], capture_output=True, text=True)
    return r.stdout.split()


def pixel(x=600, y=400):
    root = Gdk.get_default_root_window()
    p = Gdk.pixbuf_get_from_window(root, x, y, 1, 1).get_pixels()
    return tuple(p[:3])


def black():
    return pixel() == (0, 0, 0)


def white():
    return pixel() == (255, 255, 255)


def blacks_after(what, t):
    """Black, timed from t (what started the idle clock): not before --idle."""
    wait(what, black, secs=IDLE + 5)
    dt = time.time() - t
    if dt < IDLE - 0.6:
        sys.exit("FAIL: black %.1fs after, before --idle %ds" % (dt, IDLE))
    return dt


def click(x, y):
    subprocess.run(["xdotool", "mousemove", str(x), str(y), "click", "1"], check=True)


def action(name):
    subprocess.run(["gdbus", "call", "--session", "--dest", "live.nina.ui", "--object-path", "/live/nina/ui",
                    "--method", "org.gtk.Actions.Activate", name, "[]", "{}"], check=True, capture_output=True)


srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Panel)
threading.Thread(target=srv.serve_forever, daemon=True).start()
cfg = tempfile.mkdtemp()
with open(os.path.join(cfg, "panel.url"), "w") as f:
    f.write("http://127.0.0.1:%d\n" % PORT)
with open(os.path.join(cfg, "panel.token"), "w") as f:
    f.write(TOKEN)
env = dict(os.environ, NINA_CONFIG_DIR=cfg, GDK_BACKEND="x11", WEBKIT_DISABLE_COMPOSITING_MODE="1")
ui = subprocess.Popen(["/usr/bin/nina-ui", "--kiosk", "--idle", str(IDLE)], env=env)

wait("her page on screen", white)
w = wins("^Nina$")
geo = subprocess.run(["xdotool", "getwindowgeometry", w[0]], capture_output=True, text=True).stdout
if "1024x600" not in geo:
    sys.exit("FAIL: not fullscreen: %s" % geo)
action("close-window")
time.sleep(1)
if not wins("^Nina$") or ui.poll() is not None:
    sys.exit("FAIL: closed")
print("ok 1 fullscreen (1024x600), and its close does nothing")

wait("it listens to her", lambda: any(p == "/api/events" for p, _ in seen))
emit(status={"awake": False})
wait("asleep, untouched, no one there: black", black, secs=IDLE + 5)
print("ok 2 asleep, untouched, no one there: black (--idle %d from its start)" % IDLE)

t_touch = time.time()
click(600, 400)
wait("a touch lights it", white, secs=5)
wait("and wakes her", lambda: any('"wake"' in b for b, _ in done), secs=5)
if done[-1][1] != "Bearer " + TOKEN:
    sys.exit("FAIL: her wake without the token: %r" % done[-1][1])
time.sleep(1)
if any(p == "/touched" for p, _ in seen):
    sys.exit("FAIL: the touch that lit the screen reached her page")
print("ok 3 a touch on the black screen: lit, she woke (with the token), her page untouched")

print("    black again %.1fs after the touch" % blacks_after("black again", t_touch))
emit(status={"awake": True})
wait("she woke: lit", white, secs=5)
time.sleep(IDLE + 2)
if not white():
    sys.exit("FAIL: black while she is awake")
t = time.time()
emit(status={"awake": False})
print("ok 4 she woke: lit, and it stayed %ds while she was awake; asleep: black %.1fs after"
      % (IDLE + 2, blacks_after("asleep: black", t)))

emit(ev={"ev": "presence", "kind": "near", "distance": 0.8, "trend": "approaching"})
wait("someone came: lit", white, secs=5)
time.sleep(IDLE + 2)
if not white():
    sys.exit("FAIL: black while someone is there")
t = time.time()
emit(ev={"ev": "presence", "kind": "left"})
print("ok 5 the radar saw someone come: lit, and it stayed %ds; they left: black %.1fs after"
      % (IDLE + 2, blacks_after("they left: black", t)))

loads = sum(1 for p, _ in seen if p == "/")
with cond:
    state["drop"] = True
    state["n"] += 1
    cond.notify_all()
wait("her panel again: her page loaded anew", lambda: sum(1 for p, _ in seen if p == "/") > loads, secs=15)
print("ok 6 her panel started again: her page loaded anew")

ui.terminate()
ui.wait(timeout=10)
print("PASS")
