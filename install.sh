#!/usr/bin/env bash
# Window Buttons installer.
#   bash install.sh            install deps (if missing) + app-grid launcher
#   bash install.sh uninstall  undo all button changes + remove launcher
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$HERE/window_buttons.py"
ACTION="${1:-install}"

case "$ACTION" in
  install)
    echo "==> Checking dependencies (python3-gi, GTK 4, libadwaita)"
    need=()
    for p in python3-gi gir1.2-gtk-4.0 gir1.2-adw-1; do
      if ! dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed"; then
        need+=("$p")
      fi
    done
    if ((${#need[@]})); then
      echo "    missing: ${need[*]} (installing, needs sudo)"
      sudo apt-get update -q
      sudo apt-get install -y "${need[@]}"
    else
      echo "    all present"
    fi
    chmod +x "$APP"
    echo "==> Adding launcher to the app grid"
    /usr/bin/python3 "$APP" --install
    echo "==> Done. Open 'Window Buttons' from the app grid, or run:"
    echo "    python3 $APP"
    ;;
  uninstall)
    echo "==> Removing button changes"
    /usr/bin/python3 "$APP" --reset
    echo "==> Removing launcher"
    /usr/bin/python3 "$APP" --uninstall
    echo "==> Done. Reopen apps to see stock buttons."
    ;;
  *)
    echo "usage: bash install.sh [install|uninstall]" >&2
    exit 1
    ;;
esac
