#!/usr/bin/env bash
# Build dist/Window_Buttons-x86_64.AppImage.
# Needs: squashfs-tools, curl, and the GTK 4 / libadwaita typelibs
#   sudo apt install squashfs-tools gir1.2-gtk-4.0 gir1.2-adw-1
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD="$ROOT/build"
APPDIR="$BUILD/AppDir"
DIST="$ROOT/dist"
OUT="$DIST/Window_Buttons-x86_64.AppImage"
RUNTIME="$BUILD/runtime-x86_64"
RUNTIME_URL="https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-x86_64"
GIR=/usr/lib/x86_64-linux-gnu/girepository-1.0
TYPELIBS=(Adw-1 Gtk-4.0 Gdk-4.0 Gsk-4.0 Graphene-1.0 Pango-1.0 PangoCairo-1.0
          cairo-1.0 HarfBuzz-0.0 freetype2-2.0 GdkPixbuf-2.0)

command -v mksquashfs >/dev/null || { echo "missing mksquashfs: sudo apt install squashfs-tools" >&2; exit 1; }

echo "==> Assembling AppDir"
rm -rf "$BUILD/AppDir"
mkdir -p "$APPDIR/usr/share/window-buttons" "$APPDIR/usr/lib/girepository-1.0" "$DIST"
install -m 755 "$ROOT/packaging/AppRun" "$APPDIR/AppRun"
install -m 644 "$ROOT/packaging/dev.hfz.WindowButtons.desktop" "$APPDIR/"
install -m 644 "$ROOT/dev.hfz.WindowButtons.svg" "$APPDIR/"
ln -sf dev.hfz.WindowButtons.svg "$APPDIR/.DirIcon"
install -m 755 "$ROOT/window_buttons.py" "$APPDIR/usr/share/window-buttons/"
install -m 644 "$ROOT/dev.hfz.WindowButtons.svg" "$APPDIR/usr/share/window-buttons/"

echo "==> Bundling fallback typelibs"
for t in "${TYPELIBS[@]}"; do
  if [ -f "$GIR/$t.typelib" ]; then
    cp "$GIR/$t.typelib" "$APPDIR/usr/lib/girepository-1.0/"
  else
    echo "    warning: $t.typelib not found (install gir1.2-gtk-4.0 gir1.2-adw-1)"
  fi
done

if [ ! -s "$RUNTIME" ]; then
  echo "==> Downloading AppImage runtime"
  curl -fsSL -o "$RUNTIME" "$RUNTIME_URL"
fi

echo "==> Packing"
mksquashfs "$APPDIR" "$BUILD/app.squashfs" -root-owned -noappend -comp zstd -quiet -no-progress
cat "$RUNTIME" "$BUILD/app.squashfs" > "$OUT"
chmod +x "$OUT"
rm -f "$BUILD/app.squashfs"
echo "==> Built $OUT ($(du -h "$OUT" | cut -f1))"
