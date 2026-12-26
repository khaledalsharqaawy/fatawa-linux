#!/usr/bin/env bash
# تثبيت موسوعة الفتاوى (لينكس)
set -e
here="$(cd "$(dirname "$0")" && pwd)"
dest="$HOME/.local/share/Fatawa"
if ! python3 -c "import gi; gi.require_version('Gtk','3.0'); from gi.repository import Gtk" 2>/dev/null; then
  echo "ناقص مكتبات الواجهة. شغّل الأمر ده وبعدين أعد التثبيت:"
  echo "sudo apt install -y python3-gi gir1.2-gtk-3.0 gir1.2-atk-1.0"
  exit 1
fi
mkdir -p "$dest" "$HOME/.local/bin" "$HOME/.local/share/applications"
cp -f "$here/fatawa.py" "$here/fcore.py" "$here/fatawa_ui.py" "$here/index.json" "$here/bazindex.json.gz" "$dest/"
rm -f "$dest/fatawa" "$HOME/.local/bin/fatawa"
printf '#!/bin/sh\nexec python3 "%s/fatawa.py" "$@"\n' "$dest" > "$dest/fatawa"
chmod +x "$dest/fatawa"
ln -sf "$dest/fatawa" "$HOME/.local/bin/fatawa"
cat > "$HOME/.local/share/applications/fatawa.desktop" <<D
[Desktop Entry]
Type=Application
Name=موسوعة الفتاوى
Exec=$dest/fatawa
Terminal=false
Categories=Education;
D
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "ضيف ~/.local/bin للـ PATH أو شغّل: $HOME/.local/bin/fatawa";; esac
if python3 "$dest/fatawa.py" --register; then
  echo "اختصار التشغيل اتسجل: Ctrl+Shift+F3"
else
  echo "اختصار التشغيل مااتسجلش لوحده (التفاصيل والمسار فوق)."
fi
echo "تمام. شغّل بالأمر: fatawa"
echo "ولو فيه أي مشكلة: fatawa --selftest (بيطبع فحص كامل في الطرفية)"
