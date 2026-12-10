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
  8b. a page her panel opens in a new window (her setup's guide: window.open; a link with target=_blank) goes to the
     person's browser; CONTROL: about:blank opens nothing, and her own page stays in her window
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
state = {"awake": False, "n": 0, "open": b"", "setup": False, "drop": False}  # her state, as the test sets it; n counts the changes; open: for her page
HIDE_S = 5


def set_awake(a):
    with awake:
        state["awake"], state["n"] = a, state["n"] + 1
        awake.notify_all()


class Panel(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        cookie = self.headers.get("Cookie", "")
        seen.append((self.path, cookie))
        if self.path == "/api/state" and self.headers.get("Authorization") == "Bearer " + TOKEN:  # her setup mode
            body = b'{"facts": {"settings": {"setup": {"only": %s}}}}' % (b"true" if state["setup"] else b"false")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
            return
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
                    if state["drop"]:  # her restart: the stream ends
                        return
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
        elif self.path == "/api/open" and "nina_panel=" + TOKEN in cookie:  # what her page opens next (once)
            body, state["open"] = state["open"], b""
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body or b"{}")
        elif "nina_panel=" + TOKEN in cookie:
            body = PAGE
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(401)
            self.end_headers()

    def log_message(self, *_):
        pass


# her page: what the test asks it to open, as her setup's guide does (window.open, a tab named nina-setup) or as a link
PAGE = b"""<!doctype html><title>her panel</title><h1>Nina</h1><script>
setInterval(() => fetch('/api/open').then(r => r.json()).then(o => {
  if (o.how === 'window') window.open(o.url, 'nina-setup');
  if (o.how === 'guide') { // her setup's Sign in: a blank tab first, the page given to it once her panel has answered
    const w = window.open('about:blank', 'nina-setup');
    fetch('/api/open').then(() => { if (w) w.location.href = o.url; else window.open(o.url, 'nina-setup'); });
  }
  if (o.how === 'link') { const a = document.createElement('a'); a.href = o.url; a.target = '_blank'; document.body.append(a); a.click(); }
}), 300);
</script>"""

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
# the person's browser: a stand-in named as Chromium (it takes --new-window), that notes what it was given (the default
# for http and https)
xdg = tempfile.mkdtemp()
opened = os.path.join(xdg, "opened")
os.makedirs(os.path.join(xdg, "data", "applications"))
os.makedirs(os.path.join(xdg, "config"))
with open(os.path.join(xdg, "chromium"), "w") as f:
    f.write('#!/bin/sh\necho "$*" >> %s\n' % opened)
os.chmod(os.path.join(xdg, "chromium"), 0o755)
with open(os.path.join(xdg, "data", "applications", "stand-in-browser.desktop"), "w") as f:
    f.write("[Desktop Entry]\nType=Application\nName=Browser\nExec=%s %%u\n"
            "MimeType=x-scheme-handler/http;x-scheme-handler/https;\n" % os.path.join(xdg, "chromium"))
with open(os.path.join(xdg, "config", "mimeapps.list"), "w") as f:
    f.write("[Default Applications]\nx-scheme-handler/http=stand-in-browser.desktop\n"
            "x-scheme-handler/https=stand-in-browser.desktop\n")
env = dict(os.environ, NINA_CONFIG_DIR=cfg, GDK_BACKEND="x11", WEBKIT_DISABLE_COMPOSITING_MODE="1",
           XDG_DATA_HOME=os.path.join(xdg, "data"), XDG_CONFIG_HOME=os.path.join(xdg, "config"))


def browser_got():
    try:
        with open(opened) as f:
            return [line.strip() for line in f if line.strip()]
    except OSError:
        return []


def her_page_opens(how, url):
    state["open"] = ('{"how": "%s", "url": "%s"}' % (how, url)).encode()
    wait("her page asked to open it", lambda: state["open"] == b"", secs=5)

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

her_page_opens("window", "about:blank")
time.sleep(2)
if browser_got():
    sys.exit("FAIL: CONTROL: about:blank went to the browser: %s" % browser_got())
her_page_opens("window", "https://aistudio.example/step")
wait("window.open: the page in the browser", lambda: "--new-window https://aistudio.example/step" in browser_got(), secs=10)
her_page_opens("link", "https://accounts.example/signin?x=1")
wait("a link to a new tab: the page in the browser", lambda: "--new-window https://accounts.example/signin?x=1" in browser_got(), secs=10)
her_page_opens("guide", "https://accounts.example/o/oauth2/auth?client_id=x")
wait("her guide's Sign in (a blank tab, then its page): the page in the browser",
     lambda: "--new-window https://accounts.example/o/oauth2/auth?client_id=x" in browser_got(), secs=10)
time.sleep(1)
if len(browser_got()) != 3 or not visible():
    sys.exit("FAIL: the browser got %s; her window shown: %s" % (browser_got(), visible()))
print("ok 8b her page's new windows and tabs (window.open, a link, her guide's blank tab given its page): each in a new browser window, once; CONTROL: about:blank alone, nothing; her window stays hers")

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

state["setup"] = True
seen.clear()
ui = subprocess.Popen(["/usr/bin/nina-ui"], env=env)
wait("its window shown in her setup", visible)
wait("it asked her state", lambda: ("/api/state", "") in seen)
time.sleep(3)
if any(p.startswith("/?token=") or p == "/" for p, _ in seen):
    sys.exit("FAIL: her first setup: her page loaded in the window: %s" % seen)
state["setup"], state["drop"] = False, True  # she restarts with her keys
wait("her restart: its stream again", lambda: sum(1 for p, _ in seen if p == "/api/events") >= 2, secs=20)
state["drop"] = False
wait("her keys in: her page in its window", lambda: any(p.startswith("/?token=") for p, _ in seen), secs=20)
print("ok 11 her first setup: its window said where it is done, her page not loaded; restarted with her keys: her page")
action("quit")
ui.wait(timeout=10)
print("PASS")
