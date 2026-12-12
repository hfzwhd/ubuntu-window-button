# Window Buttons

A small GNOME app to restyle the minimise / maximise / close buttons in window title bars.

<p align="center"><img src="docs/screenshot.png" alt="Window Buttons app with traffic-light buttons" width="420"></p>

- **Styles:** traffic lights (round colours), outlined circles, flat icons, or GNOME default
- **Tweaks:** button size, gap, per-button colours, symbols on hover / always / never, grey out in inactive windows
- **Layout:** buttons on the left or right, hide minimise and/or maximise
- **Live preview** in the app's own title bar
- Applies to GTK 4 / libadwaita apps, optionally GTK 3 apps and Flatpak apps
- **Remove changes** puts everything back to stock GNOME

Electron apps (Chrome, VS Code, Claude, etc.) draw their own buttons and can't be restyled.

## How it works

- Writes a marked block into `~/.config/gtk-4.0/gtk.css` (and `gtk-3.0/gtk.css`). Anything else in those files is kept, and the original is backed up the first time.
- Sets `org.gnome.desktop.wm.preferences button-layout` for button order and side.
- For Flatpak apps, adds read-only access to `xdg-config/gtk-4.0` (and `gtk-3.0`) in the user's global Flatpak override. Only entries the app added are removed on reset.
- Settings are saved in `~/.config/window-buttons/config.json`.

Apps read the style when they start, so reopen them after applying. Apps that keep running in the background (e.g. GNOME Calendar) need a full quit (`flatpak kill org.gnome.Calendar`) or a log out.

## Download

Grab `Window_Buttons-x86_64.AppImage` from the [latest release](https://github.com/hfzwhd/ubuntu-window-button/releases/latest), then:

```bash
chmod +x Window_Buttons-x86_64.AppImage
./Window_Buttons-x86_64.AppImage
```

Opening it once adds "Window Buttons" to the app grid.

## Run it

Needs `python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1` (already on Ubuntu GNOME).

From source:

```bash
git clone https://github.com/hfzwhd/ubuntu-window-button.git
cd ubuntu-window-button
bash install.sh            # installs missing deps + app-grid launcher
python3 window_buttons.py  # or open "Window Buttons" from the app grid
```

As an AppImage:

```bash
bash build-appimage.sh     # needs squashfs-tools
./dist/Window_Buttons-x86_64.AppImage
```

The AppImage uses the system's Python and GTK, so it stays around 1.3 MB. Opening it once adds it to the app grid.

## Command line

```bash
window_buttons.py --reset       # remove all changes
window_buttons.py --install     # add app-grid launcher
window_buttons.py --uninstall   # remove launcher
bash install.sh uninstall       # reset + remove launcher
```

The same flags work on the AppImage.

## Releasing

Publish a release and GitHub Actions builds the AppImage and attaches it (plus a `.sha256`):

- On GitHub: **Releases → Draft a new release**, type a new tag like `v1.0.1`, **Publish release**
- Or from a terminal: `gh release create v1.0.1 --generate-notes`, or `git tag v1.0.1 && git push origin v1.0.1`
