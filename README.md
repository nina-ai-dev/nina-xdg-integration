# nina-xdg-integration

Nina on the Linux desktop: her window, `nina-ui`. GNOME first; KDE later.

`nina-ui` is her panel in a window of its own. It comes from the app grid; closing it keeps her in the top bar's tray,
where she opens again. It opens the panel of the account's own Nina, with the account's token. Nothing else: her voice,
rules and settings are her core's.

**Where it ships:** in nina-live's `nina-ui` package, together with her core
([nina-live packaging/deb](https://github.com/nina-ai-dev/nina-live/tree/main/packaging/deb); nina-split step 7,
2026-12-22). That package installs this window with `packaging/install-window.sh`, from this repository at a pinned
commit. This repository releases no package of its own any more; its last standalone `nina-ui` was v0.1.5, and
nina-live's nina-ui (0.7 and later) upgrades it.

| | |
|---|---|
| `gnome/nina-ui` | the window: GTK 3, WebKitGTK (4.1) and an AppIndicator tray icon, in Python (PyGObject) |
| `data/` | its app-grid entry, its autostart (into the tray at login), its icon |
| `packaging/build-deb.sh` | `nina-ui_VERSION_all.deb` |
| `tests/` | the window as a person meets it, in a clean container |

- **Her panel:** the address and token are read from `~/.config/nina/panel.url` and `panel.token`, which nina-core
  writes at her first start in the account. Until then the window waits and asks nothing.
- **The token:** the window opens her panel once with `?token=`; the panel keeps it as a cookie and goes on without it.
  "Open in a browser" from the tray does the same in the browser.
- **One window per account:** opening it again shows the one there.
- **She brings it up:** it listens to her in the background (her panel's event stream, with the token). When she
  wakes, her window comes on screen; when she is asleep again and no one has touched it for 5 seconds, it goes back to
  the tray. A window the person opened themselves stays until they close it.
- **A kiosk** (`nina-ui --kiosk [--idle SECONDS]`, a wall panel's session: `cage -- nina-ui --kiosk`): her panel
  fullscreen, always there, nothing closes it. The screen goes black when she is asleep, no one has touched it for
  `--idle` seconds (300) and the radar sees no one; it lights when she wakes or speaks, when someone comes, or at a
  touch, which also wakes her. When her panel starts again (a new version), her page is loaded anew.
- **Her Google sign-in** is done once in a browser at her panel's address; the window and the kiosk go on with the keys
  it left.
- **No tray** (no AppIndicator extension in the top bar, or it is off): closing the window ends it, so she is never
  hidden where nothing shows her.

The stack is the one in the archive on Ubuntu 22.04, 24.04 and 26.04 and on Debian 12: GTK 4 has no tray, and the
AppIndicator library is GTK 3's.

## Build and test

```sh
packaging/build-deb.sh 0.1.0 out/                    # out/nina-ui_0.1.0_all.deb
tests/run.sh ubuntu:24.04 out/nina-ui_0.1.0_all.deb  # Docker: Xvfb and a D-Bus session of its own
# a package of the window alone, for the tests: what people install is nina-live's nina-ui (her core and this window)
```

The test runs with stand-ins for her panel (its token, as nina-core's) and for the top bar's tray host:

1. with no panel in the account yet, the window waits; once written, it opens her panel with the token once, then its cookie;
2. its tray icon registers with the top bar;
3. closing the window hides it; it keeps running in the tray;
4. opened again from the app grid, the same window is shown and no second one starts;
5. when she wakes, her window comes on screen by itself;
6. when she sleeps, it goes back to the tray 5 seconds later, not before;
7. while the person moves the mouse in it, it stays; 5 seconds after they stop, it goes;
8. a window the person opened stays while she sleeps;
9. Quit from the tray ends it;
10. with no tray host in the top bar, closing the window ends it.

The kiosk's test (`tests/test_kiosk.py`, Xvfb at 1024x600): fullscreen and nothing closes it; black when she sleeps,
untouched, no one there; a touch lights it and wakes her (with the token) and does nothing else; she wakes: lit while she
is awake; someone comes: lit while they stay, black --idle after they leave; her panel started again: her page anew.

Passed on Ubuntu 22.04, 24.04 and 26.04 (2026-12-09).

## Licence

Anti-Capitalist Software License v1.4 (LICENSE). Nina's portrait (the icon) is from
[nina-kiosk](https://github.com/nina-ai-dev/nina-kiosk).
