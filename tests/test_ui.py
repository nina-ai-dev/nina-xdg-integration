#!/usr/bin/python3
"""The window as a person meets it, in a session of its own (tests/run.sh: Xvfb and a D-Bus session in a clean
container, with the package installed). Stand-ins: her panel (its token, as nina-core's: the page with ?token= sent on
with a cookie) and the top bar's tray host (a StatusNotifierWatcher, as GNOME's AppIndicator extension is).

  1. no panel yet in the account: it waits, asking nothing; her first start written: it opens her panel, the token once
  2. its tray icon registered with the top bar
  3. its window's close hides it: still running, in the tray
  4. opened again from the app grid: the same one shown, no second
  5. Quit from the tray: it ends
  6. CONTROL: no tray host in the top bar: closing its window ends it (never hidden where nothing shows it)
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


class Panel(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        cookie = self.headers.get("Cookie", "")
        seen.append((self.path, cookie))
        if self.path == "/?token=" + TOKEN:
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

action("quit")
ui.wait(timeout=10)
print("ok 5 Quit: it ended (exit %d)" % ui.returncode)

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
print("ok 6 CONTROL: no tray host: closing its window ended it")
print("PASS")
