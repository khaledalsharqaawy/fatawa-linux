#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fatawa encyclopedia for Linux (GTK3). Run: fatawa   |   fatawa --register   |   fatawa --selftest"""
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fcore as F  # noqa: E402

APP_NAME = "Fatawa"
DEFAULT_SHORTCUT = "<Primary><Shift>F3"
DATA = F.DATA
CFGDIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config"), "fatawa")
os.makedirs(CFGDIR, exist_ok=True)
load_json, save_json = F.load_json, F.save_json


def get_shortcut():
    return load_json(os.path.join(CFGDIR, "config.json"), {}).get("shortcut", DEFAULT_SHORTCUT)


def set_shortcut_cfg(b):
    c = load_json(os.path.join(CFGDIR, "config.json"), {})
    c["shortcut"] = b
    save_json(os.path.join(CFGDIR, "config.json"), c)


def _gs(*a):
    return subprocess.run(["gsettings"] + list(a), capture_output=True, text=True)


def _has(schema):
    return schema in _gs("list-schemas").stdout


def _reg_cinnamon(binding, cmd):
    base = "org.cinnamon.desktop.keybindings"
    if not _has(base):
        return "لا"
    cur = re.findall(r"'([^']+)'", _gs("get", base, "custom-list").stdout)
    idx = None
    for c in cur:
        p = "%s.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/%s/" % (base, c)
        if APP_NAME in _gs("get", p, "name").stdout:
            idx = c
    if idx is None:
        n = 0
        while "custom%d" % n in cur:
            n += 1
        idx = "custom%d" % n
        cur.append(idx)
        _gs("set", base, "custom-list", str(cur))
    p = "%s.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/%s/" % (base, idx)
    ok = all(_gs("set", p, k, v).returncode == 0 for k, v in
             (("name", APP_NAME), ("command", cmd), ("binding", str([binding]))))
    if not ok:
        return "لا"
    got = _gs("get", p, "binding").stdout.strip().strip("'[]\"")
    gotc = _gs("get", p, "command").stdout.strip().strip("'")
    return "نعم (Cinnamon)" if (got == binding and gotc == cmd) else "لا"


def _reg_gnome(binding, cmd):
    base = "org.gnome.settings-daemon.plugins.media-keys"
    if not _has(base):
        return "لا"
    root = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"
    cur = re.findall(r"'([^']+)'", _gs("get", base, "custom-keybindings").stdout)
    idx = None
    for c in cur:
        if APP_NAME in _gs("get", "%s.custom-keybinding:%s" % (base, c), "name").stdout:
            idx = c
    if idx is None:
        n = 0
        while root + "custom%d/" % n in cur:
            n += 1
        idx = root + "custom%d/" % n
        cur.append(idx)
        _gs("set", base, "custom-keybindings", str(cur))
    p = "%s.custom-keybinding:%s" % (base, idx)
    ok = all(_gs("set", p, k, v).returncode == 0 for k, v in
             (("name", APP_NAME), ("command", cmd), ("binding", binding)))
    if not ok:
        return "لا"
    got = _gs("get", p, "binding").stdout.strip().strip("'")
    gotc = _gs("get", p, "command").stdout.strip().strip("'")
    return "نعم (GNOME)" if (got == binding and gotc == cmd) else "لا"


def _reg_mate(binding, cmd):
    if not _has("org.mate.Marco.global-keybindings"):
        return "لا"
    mb = binding.replace("<Primary>", "<Control>")
    gk, kc = "org.mate.Marco.global-keybindings", "org.mate.Marco.keybinding-commands"
    slot = None
    for n in range(1, 13):
        c = _gs("get", kc, "command-%d" % n).stdout.strip().strip("'")
        if c == cmd:
            slot = n
            break
        if slot is None and not c:
            slot = n
    if slot is None:
        return "لا"
    ok = (_gs("set", kc, "command-%d" % slot, cmd).returncode == 0 and
          _gs("set", gk, "run-command-%d" % slot, mb).returncode == 0)
    if ok and _gs("get", gk, "run-command-%d" % slot).stdout.strip().strip("'") == mb:
        return "نعم (MATE)"
    return "لا"


def _reg_xfce(binding, cmd):
    if not shutil.which("xfconf-query"):
        return "لا"
    old = load_json(os.path.join(CFGDIR, "config.json"), {}).get("xfce_registered")
    if old and old != binding:
        subprocess.run(["xfconf-query", "-c", "xfce4-keyboard-shortcuts", "-p", "/commands/custom/" + old, "-r"],
                       capture_output=True)
    r = subprocess.run(["xfconf-query", "-c", "xfce4-keyboard-shortcuts", "-p", "/commands/custom/" + binding,
                        "-n", "-t", "string", "-s", cmd], capture_output=True, text=True)
    if r.returncode != 0:
        return "لا"
    c = load_json(os.path.join(CFGDIR, "config.json"), {})
    c["xfce_registered"] = binding
    save_json(os.path.join(CFGDIR, "config.json"), c)
    return "نعم (XFCE)"


def register_shortcut(binding):
    """Register the global shortcut that launches this program. Returns a Arabic status string."""
    cmd = os.path.join(DATA, "fatawa")
    if not os.path.exists(cmd):
        cmd = os.path.realpath(__file__)
    de = (os.environ.get("XDG_CURRENT_DESKTOP") or "").upper()
    order = ["cinnamon", "gnome", "mate", "xfce"]
    if "MATE" in de:
        order = ["mate", "cinnamon", "gnome", "xfce"]
    elif "XFCE" in de:
        order = ["xfce", "mate", "cinnamon", "gnome"]
    elif "CINNAMON" in de:
        order = ["cinnamon", "mate", "gnome", "xfce"]
    elif "GNOME" in de:
        order = ["gnome", "cinnamon", "mate", "xfce"]
    fns = {"cinnamon": _reg_cinnamon, "gnome": _reg_gnome, "mate": _reg_mate, "xfce": _reg_xfce}
    res = "لا"
    for k in order:
        try:
            res = fns[k](binding, cmd)
        except Exception:
            res = "لا"
        if res != "لا":
            break
    set_shortcut_cfg(binding)
    return res


def selftest():
    import time
    print("سطح المكتب:", os.environ.get("XDG_CURRENT_DESKTOP", "؟"), "| الجلسة:", os.environ.get("XDG_SESSION_TYPE", "؟"))
    t = time.time()
    ix = F.load_index()
    print("الفهرس: %d فتوى، %d قسم، %.1f ثانية" % (len(ix.qs), len(ix.nodes), time.time() - t))
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # noqa: F401
        print("GTK3: شغال")
    except Exception as e:
        print("GTK3 مش شغال:", e)
    print("الفتاوى المحفوظة:", F.stored_count())
    try:
        t = time.time()
        q = ix.by_number(1)
        txt = F.fetch_answer(q)
        print("الاتصال بالموقع: شغال (%d حرف، %.1f ثانية)" % (len(txt), time.time() - t))
    except Exception as e:
        print("الاتصال بالموقع فشل:", e)
    return 0


def main():
    if "--register" in sys.argv:
        i = sys.argv.index("--register")
        b = sys.argv[i + 1] if len(sys.argv) > i + 1 else get_shortcut()
        res = register_shortcut(b)
        print(res)
        if res.startswith("نعم"):
            return 0
        print("الاختصار ماتسجلش. اعمله يدوي من إعدادات الكيبورد على الأمر: %s/fatawa" % DATA)
        return 1
    if "--shortcut" in sys.argv:
        print(get_shortcut())
        return 0
    if "--selftest" in sys.argv:
        return selftest()
    import fatawa_ui
    return fatawa_ui.run()


if __name__ == "__main__":
    sys.exit(main())
