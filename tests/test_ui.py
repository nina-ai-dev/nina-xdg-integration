#!/usr/bin/python3
"""The window as a person meets it, in a session of its own (tests/run.sh: Xvfb and a D-Bus session in a clean
container, with the package installed). Stand-ins: her panel (its token, as nina-core's: the page with ?token= sent on
with a cookie) and the top bar's tray host (a StatusNotifierWatcher, as GNOME's AppIndicator extension is).

  1. no panel yet in the account: it waits, asking nothing; her first start written: it opens her panel, the token once
  2. its tray icon registered with the top bar
  3. its window's close hides it: still running, in the tray
  4. opened again from the app grid: the same one shown, no second
  5. she wakes (her panel's events): her window comes on screen by itself, from the tray
  6. she sleeps: her window goes back to the tray HIDE_S later, not before
  7. she sleeps while the person moves the mouse in her window: it stays; HIDE_S after they stop, it goes
  8. CONTROL: opened by the person while she sleeps: it stays (only a window she brought up goes by itself)
  9. Quit from the tray: it ends
  10. CONTROL: no tray host in the top bar: closing its window ends it (never hidden where nothing shows it)
"""
import http.server
import os
import subprocess
import sys
import tempfile
import threading
import time

from gi.repository import Gio, GLib

TOKEN = "f" * 64
PORT = 18770
seen = []  # her panel's requests: (path, cookie)
awake = threading.Condition()
state = {"awake": False, "n": 0}  # her state, as the test sets it; n counts the changes
HIDE_S = 5


def set_awake(a):
    with awake:
        state["awake"], state["n"] = a, state["n"] + 1
        awake.notify_all()


class Panel(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        cookie = self.headers.get("Cookie", "")
        seen.append((self.path, cookie))
        if self.path == "/api/events":  # her state as an event stream: the token as a header (no page, no cookie)
            if self.headers.get("Authorization") != "Bearer " + TOKEN:
                self.send_response(401)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            n = -1
            try:
                while True:
                    with awake:
                        awake.wait_for(lambda: state["n"] != n, timeout=1)
                        if state["n"] == n:
                            continue
                        n, a = state["n"], state["awake"]
                    self.wfile.write(b'event: status\ndata: {"floor":"FREEu","awake":%s}\n\n' % (b"true" if a else b"false"))
                    self.wfile.flush()
            except OSError:
                return
        elif self.path == "/?token=" + TOKEN:
            self.send_response(303)
            self.send_header("Set-Cookie", "nina_panel=%s; Path=/; HttpOnly; SameSite=Strict" % TOKEN)
            self.send_header("Location", "/")
            self.end_headers()
        elif "nina_panel=" + TOKEN in cookie:
            body = b"<!doctype html><title>her panel</title><h1>Nina</h1>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(401)
            self.end_headers()

    def log_message(self, *_):
        pass


WATCHER = """<node><interface name="org.kde.StatusNotifierWatcher">
<method name="RegisterStatusNotifierItem"><arg type="s" direction="in"/></method>
<method name="RegisterStatusNotifierHost"><arg type="s" direction="in"/></method>
<property name="RegisteredStatusNotifierItems" type="as" access="read"/>
<property name="IsStatusNotifierHostRegistered" type="b" access="read"/>
<property name="ProtocolVersion" type="i" access="read"/>
<signal name="StatusNotifierItemRegistered"><arg type="s"/></signal>
</interface></node>"""
items = []


def watcher(bus):
    info = Gio.DBusNodeInfo.new_for_xml(WATCHER).interfaces[0]

    def call(_c, sender, _p, _i, method, params, inv):
        if method == "RegisterStatusNotifierItem":
            items.append((sender, params.unpack()[0]))
        inv.return_value(None)

    def prop(_c, _s, _p, _i, name):
        return {"RegisteredStatusNotifierItems": GLib.Variant("as", [i[1] for i in items]),
                "IsStatusNotifierHostRegistered": GLib.Variant("b", True),
                "ProtocolVersion": GLib.Variant("i", 0)}[name]

    bus.register_object("/StatusNotifierWatcher", info, call, prop, None)
    Gio.bus_own_name_on_connection(bus, "org.kde.StatusNotifierWatcher", Gio.BusNameOwnerFlags.NONE, None, None)


def wait(what, ok, secs=20):
    end = time.time() + secs
    while time.time() < end:
        ctx.iteration(False)
        if ok():
            return
        time.sleep(0.1)
    sys.exit("FAIL: %s" % what)


def visible():
    r = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "^Nina$"], capture_output=True, text=True)
    return r.stdout.strip() != ""


def running():
    return subprocess.run(["pgrep", "-f", "/usr/bin/nina-ui"], capture_output=True).returncode == 0


def action(name):
    subprocess.run(["gdbus", "call", "--session", "--dest", "live.nina.ui", "--object-path", "/live/nina/ui",
                    "--method", "org.gtk.Actions.Activate", name, "[]", "{}"], check=True, capture_output=True)


ctx = GLib.MainContext.default()
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
watcher(bus)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Panel)
threading.Thread(target=srv.serve_forever, daemon=True).start()
cfg = tempfile.mkdtemp()
env = dict(os.environ, NINA_CONFIG_DIR=cfg, GDK_BACKEND="x11", WEBKIT_DISABLE_COMPOSITING_MODE="1")

ui = subprocess.Popen(["/usr/bin/nina-ui"], env=env)
wait("its window shown", visible)
time.sleep(4)  # longer than its retry
if seen:
    sys.exit("FAIL: CONTROL: it asked a panel before her first start wrote one: %s" % seen)
print("ok 1a CONTROL: no panel in the account yet: its window waits, asking nothing")
with open(os.path.join(cfg, "panel.url"), "w") as f:
    f.write("http://127.0.0.1:%d\n" % PORT)
with open(os.path.join(cfg, "panel.token"), "w") as f:
    f.write(TOKEN)
wait("her panel opened with its token, then by its cookie",
     lambda: ("/?token=" + TOKEN, "") in seen and any(p == "/" and TOKEN in c for p, c in seen))
print("ok 1b her first start written: her panel opened, the token once (%d requests), then its cookie" % len(seen))

wait("its tray icon registered", lambda: items)
print("ok 2 its tray icon registered with the top bar:", items[0][1])

action("close-window")
wait("closing hides its window", lambda: not visible())
time.sleep(1)
if not running():
    sys.exit("FAIL: closing its window ended it")
print("ok 3 its window closed: hidden, still running in the tray")

second = subprocess.run(["/usr/bin/nina-ui"], env=env, timeout=20)
wait("opened again: its window shown", visible)
n = subprocess.run(["pgrep", "-cf", "/usr/bin/nina-ui"], capture_output=True, text=True).stdout.strip()
if second.returncode != 0 or n != "1":
    sys.exit("FAIL: a second launch: exit %d, %s running" % (second.returncode, n))
print("ok 4 opened again from the app grid: the same window shown, one running")

wait("it listens to her (her events, with its token)", lambda: ("/api/events", "") in seen)
action("hide")
wait("hidden", lambda: not visible())
set_awake(True)
wait("she woke: her window on screen", visible, secs=5)
print("ok 5 she woke: her window came on screen by itself")

set_awake(False)
t = time.time()
wait("she slept: her window back in the tray", lambda: not visible(), secs=HIDE_S + 4)
dt = time.time() - t
if dt < HIDE_S - 0.5:
    sys.exit("FAIL: hidden %.1fs after she slept, before %ds" % (dt, HIDE_S))
print("ok 6 she slept: her window went back to the tray %.1fs later" % dt)

set_awake(True)
wait("she woke again", visible, secs=5)
wid = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "^Nina$"], capture_output=True,
                     text=True).stdout.split()[0]
set_awake(False)
t = time.time()
while time.time() - t < HIDE_S + 3:  # the person at her window, past HIDE_S
    subprocess.run(["xdotool", "mousemove", "--window", wid, str(100 + int(time.time() * 7) % 300), "200"])
    ctx.iteration(False)
    time.sleep(0.4)
    if not visible():
        sys.exit("FAIL: hidden while the person was using her window")
t = time.time()
wait("the person stopped: her window back in the tray", lambda: not visible(), secs=HIDE_S + 4)
print("ok 7 asleep, the person at her window: it stayed %ds; %.1fs after they stopped, it went" % (HIDE_S + 3, time.time() - t))

action("show")
wait("the person opened it", visible)
time.sleep(HIDE_S + 3)
if not visible():
    sys.exit("FAIL: CONTROL: the window the person opened went by itself")
print("ok 8 CONTROL: opened by the person while she sleeps: it stayed %ds" % (HIDE_S + 3))

action("quit")
ui.wait(timeout=10)
print("ok 9 Quit: it ended (exit %d)" % ui.returncode)

# the tray host leaves: its name given up, as GNOME's extension does when it is turned off (a locked screen)
bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ReleaseName",
              GLib.Variant("(s)", ("org.kde.StatusNotifierWatcher",)), None, Gio.DBusCallFlags.NONE, 2000, None)
ui = subprocess.Popen(["/usr/bin/nina-ui"], env=env)
wait("its window shown, no tray host", visible)
action("close-window")
try:
    ui.wait(timeout=10)
except subprocess.TimeoutExpired:
    sys.exit("FAIL: no tray host, and closing its window hid it")
print("ok 10 CONTROL: no tray host: closing its window ended it")
print("PASS")
