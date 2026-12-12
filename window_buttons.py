#!/usr/bin/env python3
"""Window Buttons: restyle GNOME's minimise / maximise / close buttons.

Writes a managed block into ~/.config/gtk-4.0/gtk.css (and gtk-3.0) and sets
the button layout via gsettings. Anything else in those files is left alone.

  window_buttons.py              open the app
  window_buttons.py --reset      remove all changes (back to stock GNOME)
  window_buttons.py --install    add a launcher to the app grid
  window_buttons.py --uninstall  remove the launcher
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

APP_ID = "dev.hfz.WindowButtons"
MARK_BEGIN = "/* >>> window-buttons: managed by the Window Buttons app, edits here get overwritten >>> */"
MARK_END = "/* <<< window-buttons <<< */"
WM_SCHEMA = "org.gnome.desktop.wm.preferences"

CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
DATA_HOME = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
STATE_FILE = CONFIG_HOME / "window-buttons" / "config.json"
GTK4_CSS = CONFIG_HOME / "gtk-4.0" / "gtk.css"
GTK3_CSS = CONFIG_HOME / "gtk-3.0" / "gtk.css"
DESKTOP_FILE = DATA_HOME / "applications" / f"{APP_ID}.desktop"

STYLES = [
    ("mac", "Traffic lights"),
    ("outline", "Outlined circles"),
    ("flat", "Flat icons"),
    ("default", "GNOME default (size and layout only)"),
]
GLYPHS = [("hover", "On hover"), ("always", "Always"), ("never", "Never")]
SIDES = [("right", "Right"), ("left", "Left")]

DEFAULTS = {
    "style": "mac",
    "close": "#ff5f57",
    "minimize": "#febc2e",
    "maximize": "#28c840",
    "size": 16,
    "spacing": 8,
    "glyphs": "hover",
    "grey_inactive": True,
    "side": "right",
    "show_minimize": True,
    "show_maximize": True,
    "gtk3": True,
    "flatpak": True,
}
KINDS = ("close", "minimize", "maximize")

# Flatpak apps are sandboxed and can't see ~/.config/gtk-*/gtk.css unless the
# folder is shared with them. We add read-only access in the user-level global
# override (same file `flatpak override --user` writes to).
FLATPAK_OVERRIDE = DATA_HOME / "flatpak" / "overrides" / "global"
FP_GTK4 = "xdg-config/gtk-4.0:ro"
FP_GTK3 = "xdg-config/gtk-3.0:ro"


# --------------------------------------------------------------------------- config

def load_state():
    """Returns (cfg, meta). meta holds original_layout and flatpak_added."""
    try:
        data = json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        data = {}
    cfg = dict(DEFAULTS)
    cfg.update({k: v for k, v in data.get("config", {}).items() if k in DEFAULTS})
    meta = {
        "original_layout": data.get("original_layout"),
        "flatpak_added": list(data.get("flatpak_added", [])),
    }
    return cfg, meta


def save_state(cfg, meta):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {"config": cfg, **meta}
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2))
    os.replace(tmp, STATE_FILE)


# --------------------------------------------------------------------------- flatpak

def flatpak_available():
    return shutil.which("flatpak") is not None


def _fp_base(entry):
    """'xdg-config/gtk-4.0:ro' -> 'xdg-config/gtk-4.0' (ignores negation '!')."""
    return entry.lstrip("!").split(":", 1)[0].rstrip("/")


def _fp_load():
    from gi.repository import GLib
    kf = GLib.KeyFile()
    try:
        kf.load_from_file(str(FLATPAK_OVERRIDE),
                          GLib.KeyFileFlags.KEEP_COMMENTS | GLib.KeyFileFlags.KEEP_TRANSLATIONS)
    except GLib.Error:
        pass
    try:
        fs = [e for e in kf.get_string_list("Context", "filesystems") if e]
    except GLib.Error:
        fs = []
    return kf, fs


def _fp_save(kf, fs):
    from gi.repository import GLib
    if fs:
        kf.set_string_list("Context", "filesystems", fs)
    else:
        try:
            kf.remove_key("Context", "filesystems")
            if kf.has_group("Context") and not kf.get_keys("Context")[0]:
                kf.remove_group("Context")
        except GLib.Error:
            pass
    if not kf.get_groups()[0]:
        if FLATPAK_OVERRIDE.exists():
            FLATPAK_OVERRIDE.unlink()
        return
    FLATPAK_OVERRIDE.parent.mkdir(parents=True, exist_ok=True)
    kf.save_to_file(str(FLATPAK_OVERRIDE))


def flatpak_sync(wanted, added):
    """Make sure every entry in `wanted` is shared with Flatpak apps.
    Only ever removes entries this app added itself (tracked in `added`).
    Returns the updated `added` list."""
    if not flatpak_available() and not FLATPAK_OVERRIDE.exists():
        return added
    kf, fs = _fp_load()
    changed = False
    added = list(added)
    # remove what we added but no longer want
    for entry in [a for a in added if a not in wanted]:
        if entry in fs:
            fs.remove(entry)
            changed = True
        added.remove(entry)
    # add what we want and isn't already shared (in any form)
    present = {_fp_base(e) for e in fs if not e.startswith("!")}
    for entry in wanted:
        if _fp_base(entry) not in present:
            fs.append(entry)
            added.append(entry)
            changed = True
    if changed:
        _fp_save(kf, fs)
    return added


# --------------------------------------------------------------------------- CSS

def layout_string(cfg):
    order = ["close", "minimize", "maximize"] if cfg["side"] == "left" else ["minimize", "maximize", "close"]
    buttons = ",".join(b for b in order if b == "close" or cfg[f"show_{b}"])
    return f"{buttons}:appmenu" if cfg["side"] == "left" else f"appmenu:{buttons}"


def _glyph_colours(cfg):
    """(normal colour, hover colour) for the little x / - / + symbols."""
    ink = "rgba(0,0,0,0.55)"
    return {
        "always": (ink, ink),
        "hover": ("transparent", ink),
        "never": ("transparent", "transparent"),
    }[cfg["glyphs"]]


def css_gtk4(cfg):
    s = int(cfg["size"])
    icon = max(8, round(s * 0.6))
    btn = "windowcontrols > button"
    out = [
        f"windowcontrols {{ border-spacing: {int(cfg['spacing'])}px; }}",
        f"{btn} {{ min-width: {s + 4}px; min-height: {s + 4}px; padding: 0; margin: 0; }}",
        f"{btn} > image {{ min-width: {s}px; min-height: {s}px; padding: 0; "
        f"border-radius: 9999px; -gtk-icon-size: {icon}px; }}",
    ]
    style = cfg["style"]
    if style == "default":
        return "\n".join(out)

    out.append(f"{btn}, {btn}:hover, {btn}:active, {btn}:checked "
               "{ background: none; box-shadow: none; border: none; }")

    if style == "mac":
        normal, hover = _glyph_colours(cfg)
        out.append(f"{btn} > image {{ color: {normal}; box-shadow: none; }}")
        out.append(f"{btn}:hover > image {{ color: {hover}; }}")
        for k in KINDS:
            out.append(f"{btn}.{k} > image {{ background-color: {cfg[k]}; }}")
        if cfg["grey_inactive"]:
            out.append(f"{btn}:backdrop > image {{ background-color: rgba(128,128,128,0.45); }}")
            for k in KINDS:
                out.append(f"{btn}.{k}:backdrop:hover > image {{ background-color: {cfg[k]}; }}")
        out.append(f"{btn}:active > image {{ opacity: 0.7; }}")

    elif style == "outline":
        normal, _ = _glyph_colours(cfg)
        for k in KINDS:
            glyph = cfg[k] if normal != "transparent" else "transparent"
            hover_glyph = "transparent" if cfg["glyphs"] == "never" else "white"
            out.append(f"{btn}.{k} > image {{ background: none; color: {glyph}; "
                       f"box-shadow: inset 0 0 0 2px {cfg[k]}; }}")
            out.append(f"{btn}.{k}:hover > image {{ background-color: {cfg[k]}; color: {hover_glyph}; }}")
        if cfg["grey_inactive"]:
            out.append(f"{btn}:backdrop > image {{ box-shadow: inset 0 0 0 2px rgba(128,128,128,0.5); "
                       "color: transparent; }")
        out.append(f"{btn}:active > image {{ opacity: 0.7; }}")

    elif style == "flat":
        out.append(f"{btn} > image {{ background: none; box-shadow: none; }}")
        out.append(f"{btn}:hover > image {{ background-color: alpha(currentColor, 0.12); }}")
        out.append(f"{btn}.close:hover > image {{ background-color: {cfg['close']}; color: white; }}")
        out.append(f"{btn}:active > image {{ opacity: 0.7; }}")

    return "\n".join(out)


def css_gtk3(cfg):
    def sel(suffix=""):
        return (f"headerbar button.titlebutton{suffix}, "
                f".titlebar button.titlebutton{suffix}")

    s = int(cfg["size"])
    half = max(0, int(cfg["spacing"]) // 2)
    out = [f"{sel()} {{ min-width: {s}px; min-height: {s}px; padding: 0; margin: 0 {half}px; "
           "border-radius: 9999px; }"]
    style = cfg["style"]
    if style == "default":
        return "\n".join(out)

    out.append(f"{sel()}, {sel(':hover')}, {sel(':active')} "
               "{ border: none; box-shadow: none; background-image: none; -gtk-icon-shadow: none; }")
    if style == "mac":
        normal, hover = _glyph_colours(cfg)
        out.append(f"{sel()} {{ color: {normal}; -gtk-icon-transform: scale(0.7); }}")
        out.append(f"{sel(':hover')} {{ color: {hover}; }}")
        for k in KINDS:
            out.append(f"{sel('.' + k)} {{ background-color: {cfg[k]}; }}")
        if cfg["grey_inactive"]:
            out.append(f"{sel(':backdrop')} {{ background-color: rgba(128,128,128,0.45); }}")
            for k in KINDS:
                out.append(f"{sel('.' + k + ':backdrop:hover')} {{ background-color: {cfg[k]}; }}")
    elif style == "outline":
        for k in KINDS:
            glyph = "transparent" if cfg["glyphs"] != "always" else cfg[k]
            out.append(f"{sel('.' + k)} {{ background-color: transparent; color: {glyph}; "
                       f"box-shadow: inset 0 0 0 2px {cfg[k]}; -gtk-icon-transform: scale(0.7); }}")
            hover_glyph = "transparent" if cfg["glyphs"] == "never" else "white"
            out.append(f"{sel('.' + k + ':hover')} {{ background-color: {cfg[k]}; color: {hover_glyph}; }}")
    elif style == "flat":
        out.append(f"{sel()} {{ background-color: transparent; }}")
        out.append(f"{sel(':hover')} {{ background-color: alpha(currentColor, 0.12); }}")
        out.append(f"{sel('.close:hover')} {{ background-color: {cfg['close']}; color: white; }}")
    return "\n".join(out)


# --------------------------------------------------------------------------- files

def strip_block(text):
    while MARK_BEGIN in text:
        start = text.index(MARK_BEGIN)
        end = text.find(MARK_END, start)
        end = len(text) if end == -1 else end + len(MARK_END)
        text = text[:start].rstrip("\n") + "\n" + text[end:].lstrip("\n")
    return text.strip("\n")


def write_block(path, css):
    """Put `css` in our managed block of `path` (or remove the block if css is None)."""
    old = path.read_text() if path.exists() else ""
    if path.exists() and old.strip() and MARK_BEGIN not in old:
        backup = path.with_name(f"gtk.css.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(path, backup)
    rest = strip_block(old)
    parts = [p for p in (rest, f"{MARK_BEGIN}\n{css}\n{MARK_END}" if css else "") if p]
    if not parts:
        if path.exists():
            path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".css.tmp")
    tmp.write_text("\n\n".join(parts) + "\n")
    os.replace(tmp, path)


def wm_settings():
    from gi.repository import Gio
    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup(WM_SCHEMA, True) is None:
        return None
    return Gio.Settings.new(WM_SCHEMA)


def apply_config(cfg):
    _, meta = load_state()
    settings = wm_settings()
    if settings is not None and meta["original_layout"] is None:
        meta["original_layout"] = settings.get_string("button-layout")
    write_block(GTK4_CSS, css_gtk4(cfg))
    write_block(GTK3_CSS, css_gtk3(cfg) if cfg["gtk3"] else None)
    if settings is not None:
        settings.set_string("button-layout", layout_string(cfg))
        settings.sync()
    wanted = []
    if cfg["flatpak"]:
        wanted.append(FP_GTK4)
        if cfg["gtk3"]:
            wanted.append(FP_GTK3)
    meta["flatpak_added"] = flatpak_sync(wanted, meta["flatpak_added"])
    save_state(cfg, meta)


def reset_all():
    cfg, meta = load_state()
    write_block(GTK4_CSS, None)
    write_block(GTK3_CSS, None)
    settings = wm_settings()
    if settings is not None:
        if meta["original_layout"]:
            settings.set_string("button-layout", meta["original_layout"])
        else:
            settings.reset("button-layout")
        settings.sync()
    meta["flatpak_added"] = flatpak_sync([], meta["flatpak_added"])
    meta["original_layout"] = None
    save_state(cfg, meta)


ICON_DIR = DATA_HOME / "icons" / "hicolor" / "scalable" / "apps"


def install_launcher():
    appimage = os.environ.get("APPIMAGE")
    if appimage:
        exec_line = f"\"{appimage}\""
    else:
        exec_line = f"/usr/bin/python3 \"{Path(__file__).resolve()}\""
    icon_name = "preferences-desktop-appearance"
    bundled_icon = Path(__file__).resolve().parent / f"{APP_ID}.svg"
    if bundled_icon.exists():
        ICON_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(bundled_icon, ICON_DIR / f"{APP_ID}.svg")
        icon_name = APP_ID
    DESKTOP_FILE.parent.mkdir(parents=True, exist_ok=True)
    DESKTOP_FILE.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Window Buttons\n"
        "Comment=Restyle the minimise, maximise and close buttons\n"
        f"Exec={exec_line}\n"
        f"Icon={icon_name}\n"
        "Terminal=false\n"
        "Categories=Settings;DesktopSettings;GTK;\n"
        "Keywords=titlebar;close;minimize;maximize;buttons;theme;\n"
        f"StartupWMClass={APP_ID}\n"
    )
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(DESKTOP_FILE.parent)], check=False)
    print(f"Launcher installed: {DESKTOP_FILE}")


def uninstall_launcher():
    for f in (DESKTOP_FILE, ICON_DIR / f"{APP_ID}.svg"):
        if f.exists():
            f.unlink()
    print("Launcher removed.")


# --------------------------------------------------------------------------- UI

def run_app():
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gio, GLib, Gtk

    def to_rgba(hex_str):
        rgba = Gdk.RGBA()
        rgba.parse(hex_str)
        return rgba

    def to_hex(rgba):
        return "#{:02x}{:02x}{:02x}".format(*(round(c * 255) for c in (rgba.red, rgba.green, rgba.blue)))

    class Window(Adw.ApplicationWindow):
        def __init__(self, app):
            super().__init__(application=app, title="Window Buttons",
                             default_width=540, default_height=760)
            self.cfg, _ = load_state()
            self.loading = True

            self.provider = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(), self.provider,
                Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)

            self.header = Adw.HeaderBar()
            view = Adw.ToolbarView()
            view.add_top_bar(self.header)
            self.toasts = Adw.ToastOverlay()
            view.set_content(self.toasts)
            self.set_content(view)

            page = Adw.PreferencesPage()
            self.toasts.set_child(page)

            # Preview hint
            hint = Adw.PreferencesGroup(
                description="The buttons at the top of this window are a live preview. "
                            "Press Apply to use them everywhere, then reopen Files.")
            page.add(hint)

            # Look
            look = Adw.PreferencesGroup(title="Look")
            page.add(look)
            self.style_row = self._combo("Style", STYLES, "style")
            look.add(self.style_row)
            self.size_row = self._spin("Button size", "Pixels", 12, 32, "size")
            look.add(self.size_row)
            self.spacing_row = self._spin("Gap between buttons", "Pixels", 0, 20, "spacing")
            look.add(self.spacing_row)
            self.glyph_row = self._combo("Show symbols", GLYPHS, "glyphs")
            look.add(self.glyph_row)
            self.grey_row = self._switch("Grey out in inactive windows",
                                         "Colours come back when you hover", "grey_inactive")
            look.add(self.grey_row)

            # Colours
            colours = Adw.PreferencesGroup(title="Colours")
            reset_colours = Gtk.Button(label="Defaults", valign=Gtk.Align.CENTER)
            reset_colours.add_css_class("flat")
            reset_colours.connect("clicked", self._reset_colours)
            colours.set_header_suffix(reset_colours)
            page.add(colours)
            self.colour_rows = {}
            self.colour_buttons = {}
            for kind, label in (("close", "Close"), ("minimize", "Minimise"), ("maximize", "Maximise")):
                row = Adw.ActionRow(title=label)
                btn = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False),
                                            valign=Gtk.Align.CENTER)
                btn.set_rgba(to_rgba(self.cfg[kind]))
                btn.connect("notify::rgba", self._on_colour, kind)
                row.add_suffix(btn)
                row.set_activatable_widget(btn)
                colours.add(row)
                self.colour_rows[kind] = row
                self.colour_buttons[kind] = btn

            # Layout
            layout = Adw.PreferencesGroup(title="Layout")
            page.add(layout)
            layout.add(self._combo("Side", SIDES, "side"))
            layout.add(self._switch("Minimise button", None, "show_minimize"))
            layout.add(self._switch("Maximise button", None, "show_maximize"))

            # Advanced
            adv = Adw.PreferencesGroup(title="Other apps")
            page.add(adv)
            adv.set_description("Chrome, VS Code, Claude and other Electron apps draw their own "
                                "buttons and can't be changed.")
            adv.add(self._switch("Also restyle older GTK 3 apps", None, "gtk3"))
            fp_row = self._switch("Also restyle Flatpak apps",
                                  "Gives Flatpak apps read-only access to the style file", "flatpak")
            if not flatpak_available():
                fp_row.set_sensitive(False)
                fp_row.set_subtitle("Flatpak isn't installed")
            adv.add(fp_row)

            # Bottom bar
            bar = Gtk.Box(spacing=12, margin_top=12, margin_bottom=12,
                          margin_start=12, margin_end=12, halign=Gtk.Align.END)
            reset_btn = Gtk.Button(label="Remove changes")
            reset_btn.add_css_class("destructive-action")
            reset_btn.connect("clicked", self._on_reset)
            apply_btn = Gtk.Button(label="Apply")
            apply_btn.add_css_class("suggested-action")
            apply_btn.connect("clicked", self._on_apply)
            bar.append(reset_btn)
            bar.append(apply_btn)
            view.add_bottom_bar(bar)

            action = Gio.SimpleAction.new("restart-files", None)
            action.connect("activate", self._restart_files)
            self.add_action(action)

            self.loading = False
            self._refresh()

        # ---- row helpers
        def _combo(self, title, options, key):
            row = Adw.ComboRow(title=title, model=Gtk.StringList.new([label for _, label in options]))
            keys = [k for k, _ in options]
            row.set_selected(keys.index(self.cfg[key]) if self.cfg[key] in keys else 0)

            def changed(r, _p):
                self.cfg[key] = keys[r.get_selected()]
                self._refresh()
            row.connect("notify::selected", changed)
            return row

        def _spin(self, title, subtitle, lo, hi, key):
            row = Adw.SpinRow.new_with_range(lo, hi, 1)
            row.set_title(title)
            row.set_subtitle(subtitle)
            row.set_value(self.cfg[key])

            def changed(r, _p):
                self.cfg[key] = int(r.get_value())
                self._refresh()
            row.connect("notify::value", changed)
            return row

        def _switch(self, title, subtitle, key):
            row = Adw.SwitchRow(title=title)
            if subtitle:
                row.set_subtitle(subtitle)
            row.set_active(bool(self.cfg[key]))

            def changed(r, _p):
                self.cfg[key] = r.get_active()
                self._refresh()
            row.connect("notify::active", changed)
            return row

        # ---- events
        def _on_colour(self, btn, _p, kind):
            self.cfg[kind] = to_hex(btn.get_rgba())
            self._refresh()

        def _reset_colours(self, _btn):
            for kind in KINDS:
                self.colour_buttons[kind].set_rgba(to_rgba(DEFAULTS[kind]))

        def _refresh(self):
            if self.loading:
                return
            style = self.cfg["style"]
            coloured = style in ("mac", "outline")
            self.glyph_row.set_sensitive(coloured)
            self.grey_row.set_sensitive(coloured)
            self.colour_rows["close"].set_sensitive(style != "default")
            for kind in ("minimize", "maximize"):
                self.colour_rows[kind].set_sensitive(coloured)
            css = css_gtk4(self.cfg)
            if hasattr(self.provider, "load_from_string"):
                self.provider.load_from_string(css)
            else:
                self.provider.load_from_data(css, -1)
            self.header.set_decoration_layout(layout_string(self.cfg))

        def _on_apply(self, _btn):
            try:
                apply_config(self.cfg)
            except Exception as exc:  # show it, don't crash
                self.toasts.add_toast(Adw.Toast(title=f"Couldn't apply: {exc}", timeout=8))
                return
            toast = Adw.Toast(title="Applied. Reopen apps to see it.", timeout=8,
                              button_label="Restart Files", action_name="win.restart-files")
            self.toasts.add_toast(toast)

        def _on_reset(self, _btn):
            try:
                reset_all()
            except Exception as exc:
                self.toasts.add_toast(Adw.Toast(title=f"Couldn't reset: {exc}", timeout=8))
                return
            self.toasts.add_toast(Adw.Toast(
                title="Back to stock GNOME buttons.", timeout=8,
                button_label="Restart Files", action_name="win.restart-files"))

        def _restart_files(self, *_a):
            if not shutil.which("nautilus"):
                self.toasts.add_toast(Adw.Toast(title="Files (nautilus) not found."))
                return
            subprocess.run(["nautilus", "-q"], check=False)
            GLib.timeout_add(800, lambda: (subprocess.Popen(["nautilus", "--new-window"]), False)[1])

    class App(Adw.Application):
        def __init__(self):
            super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

        def do_activate(self):
            win = self.get_active_window() or Window(self)
            win.present()

    return App().run([sys.argv[0]])


def main():
    args = sys.argv[1:]
    if "--reset" in args:
        reset_all()
        print("Window buttons reset to stock GNOME. Reopen apps to see it.")
        return 0
    if "--install" in args:
        install_launcher()
        return 0
    if "--uninstall" in args:
        uninstall_launcher()
        return 0
    # Running as an AppImage: keep the app-grid launcher pointing at this file,
    # so double-clicking the AppImage once is all the "install" it needs.
    appimage = os.environ.get("APPIMAGE")
    if appimage:
        try:
            current = DESKTOP_FILE.read_text() if DESKTOP_FILE.exists() else ""
            if f"Exec=\"{appimage}\"" not in current:
                install_launcher()
        except OSError:
            pass
    return run_app()


if __name__ == "__main__":
    sys.exit(main())
