# -*- coding: utf-8 -*-
"""Fatawa encyclopedia for Linux (GTK3, Orca friendly). Same features and keys as the Windows version."""
import os
import subprocess
import sys
import threading
import time

import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Atk, Gdk, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

import fcore as F  # noqa: E402

APP_ID = "org.khaled.Fatawa"
APP_TITLE = "موسوعة الفتاوى"
PAGE_SIZE = 100
FONT_SIZES = [11, 12, 14, 16, 18, 20, 24, 28]
SOURCE_NAMES = ["فتاوى الإسلام سؤال وجواب", "فتاوى ابن باز", "المصدرين مع بعض"]

HELP = ("المصدر من قايمة المصدر فوق: الإسلام سؤال وجواب أو فتاوى ابن باز | F8 تبديل المصدر | F4 المفضلة | F3 بحث | "
        "F5 المساعد | F7 أسئلة من اختياري | Ctrl+H السجل | Ctrl+D فتوى اليوم | اكتب رقم السؤال في القايمة للانتقال له | "
        "PageDown وPageUp الصفحة التالية والسابقة | Enter فتح | Backspace أو Esc رجوع | Ctrl+G رقم السؤال | "
        "F2 أونلاين/أوفلاين | F6 تحميل أقسام للأوفلاين | F إضافة أو إزالة من المفضلة | F9 تشخيص | Ctrl+Q خروج | F1 مساعدة")

R_NEXT, R_PREV, R_REFRESH, R_DELETED = 101, 102, 103, 104


def label(text):
    l = Gtk.Label(label=text)
    l.set_xalign(0)
    l.set_line_wrap(True)
    return l


class Win(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=APP_TITLE)
        self.set_default_size(820, 640)
        self.cfg = F.load_config()
        self.favs = F.Favs()
        self.hist = F.Hist()
        self.islam_ix = None
        self.baz_ix = None
        self.merged_ix = None
        self.ix = None
        self.baz_note = False
        self.setting = False
        self.stack = []
        self.in_favs = False
        self.in_results = False
        self.res_title = ""
        self.res_nums = []
        self.page = 0
        self.items = []
        self.titles = []
        self.cur_nums = []
        self.typed = ""
        self.typed_at = 0.0
        self.quiet = False
        self.build()
        self.connect("key-press-event", self.on_key)
        self.set_sensitive(False)
        self.say("بحمّل الفهرس، ثانية واحدة")
        threading.Thread(target=self._load, daemon=True).start()

    # ---------------------------------------------------------------- speech
    def say(self, msg):
        self.status.set_text(msg)
        try:
            ao = self.status.get_accessible()
            ao.set_name(msg)
            if hasattr(ao, "announce"):
                ao.announce(msg)
            else:
                ao.notify_state_change(Atk.StateType.SHOWING, True)
        except Exception:
            pass
        F.diag("say: " + msg[:120])

    def say_async(self, msg):
        GLib.idle_add(lambda: self.say(msg) or False)

    def info(self, msg, owner=None):
        self.say(msg)
        d = Gtk.MessageDialog(transient_for=owner or self, modal=True, message_type=Gtk.MessageType.INFO,
                              buttons=Gtk.ButtonsType.OK, text=msg)
        d.run()
        d.destroy()

    def ask(self, msg, owner=None):
        d = Gtk.MessageDialog(transient_for=owner or self, modal=True, message_type=Gtk.MessageType.QUESTION,
                              buttons=Gtk.ButtonsType.YES_NO, text=msg)
        r = d.run()
        d.destroy()
        return r == Gtk.ResponseType.YES

    def run_blocking(self, fn):
        """Runs fn in a thread while keeping the window alive. Returns (result, error)."""
        box = {}

        def work():
            try:
                box["r"] = fn()
            except Exception as e:
                box["e"] = e
        t = threading.Thread(target=work, daemon=True)
        t.start()
        while t.is_alive():
            while Gtk.events_pending():
                Gtk.main_iteration_do(False)
            time.sleep(0.02)
        return box.get("r"), box.get("e")

    # ---------------------------------------------------------------- layout
    def build(self):
        vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        vb.set_border_width(8)
        self.add(vb)
        row = Gtk.Box(spacing=6)
        vb.pack_start(row, False, False, 0)
        l1 = Gtk.Label(label="_المصدر:", use_underline=True)
        self.src_cb = Gtk.ComboBoxText()
        for n in ("الإسلام سؤال وجواب", "فتاوى ابن باز", "المصدرين مع بعض"):
            self.src_cb.append_text(n)
        self.src_cb.set_active(0)
        l1.set_mnemonic_widget(self.src_cb)
        self.src_cb.get_accessible().set_name("المصدر")
        self.src_cb.connect("changed", self.on_src_changed)
        l2 = Gtk.Label(label="ال_وضع:", use_underline=True)
        self.mode_cb = Gtk.ComboBoxText()
        for n in ("أونلاين", "أوفلاين"):
            self.mode_cb.append_text(n)
        self.mode_cb.set_active(1 if self.cfg["offline"] else 0)
        l2.set_mnemonic_widget(self.mode_cb)
        self.mode_cb.get_accessible().set_name("الوضع")
        self.mode_cb.connect("changed", self.on_mode_changed)
        l3 = Gtk.Label(label="_رقم السؤال:", use_underline=True)
        self.num = Gtk.Entry()
        self.num.set_hexpand(True)
        l3.set_mnemonic_widget(self.num)
        self.num.get_accessible().set_name("رقم السؤال")
        self.num.connect("key-press-event", self.on_num_key)
        for w in (l1, self.src_cb, l2, self.mode_cb, l3, self.num):
            row.pack_start(w, w is self.num, True, 0)
        self.path = label("")
        vb.pack_start(self.path, False, False, 0)
        self.store = Gtk.ListStore(str)
        self.tv = Gtk.TreeView(model=self.store)
        self.tv.set_headers_visible(False)
        self.tv.set_enable_search(False)
        self.tv.append_column(Gtk.TreeViewColumn("الأقسام والأسئلة", Gtk.CellRendererText(), text=0))
        self.tv.get_accessible().set_name("الأقسام والأسئلة")
        self.tv.connect("key-press-event", self.on_list_key)
        self.tv.connect("row-activated", lambda v, p, c: self.enter())
        sw = Gtk.ScrolledWindow()
        sw.set_vexpand(True)
        sw.add(self.tv)
        vb.pack_start(sw, True, True, 0)
        self.status = label("")
        self.status.set_selectable(True)
        self.status.get_accessible().set_role(Atk.Role.STATUSBAR)
        vb.pack_start(self.status, False, False, 0)

    # ---------------------------------------------------------------- loading
    def _load(self):
        try:
            ix = F.load_index()
            GLib.idle_add(self._loaded, ix, None)
        except Exception as e:
            GLib.idle_add(self._loaded, None, e)

    def _loaded(self, ix, err):
        if err:
            self.say("مش قادر أحمّل الفهرس: %s" % err)
            return False
        self.islam_ix = ix
        self.ix = ix
        self.set_sensitive(True)
        self.refill()
        self.tv.grab_focus()
        return False

    # ---------------------------------------------------------------- helpers
    def mode_name(self):
        return "أوفلاين" if self.cfg["offline"] else "أونلاين"

    def set_title_text(self):
        sec = "الأقسام الرئيسية"
        if self.in_results:
            sec = "نتائج: " + self.res_title
        elif self.in_favs:
            sec = "المفضلة"
        elif self.stack:
            sec = self.ix.nodes[self.stack[-1]].title
        if self.page > 0:
            sec = "%s، صفحة %d" % (sec, self.page + 1)
        self.set_title("%s - %s - %s" % (sec, APP_TITLE, self.mode_name()))

    def only_stored(self, nums):
        out = []
        for n in nums:
            q = self.ix.by_number(n)
            if q and F.is_stored(q.aid):
                out.append(n)
        return out

    def add_node(self, nid):
        n = self.ix.nodes[nid]
        if self.cfg["offline"]:
            c = len(self.only_stored(self.ix.subtree_q(nid)))
            if c == 0:
                return
            self.items.append(("node", nid))
            self.titles.append("%s (%d سؤال محفوظ)" % (n.title, c))
            return
        self.items.append(("node", nid))
        self.titles.append("%s (%d سؤال)" % (n.title, n.total))

    def add_paged(self, kind, nums, p):
        total = len(nums)
        pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        self.page = max(0, min(self.page, pages - 1))
        start = self.page * PAGE_SIZE
        end = min(start + PAGE_SIZE, total)
        if pages > 1:
            p = "%s، صفحة %d من %d (%d سؤال)" % (p, self.page + 1, pages, total)
        if self.page > 0:
            self.items.append(("prevpage", 0))
            self.titles.append("الصفحة السابقة (الأسئلة من %d إلى %d)" % (start - PAGE_SIZE + 1, start))
        self.cur_nums = nums
        for i, qn in enumerate(nums[start:end]):
            q = self.ix.by_number(qn)
            self.items.append((kind, qn))
            self.titles.append("سؤال %d: %s" % (start + i + 1, q.title))
        if end < total:
            self.items.append(("nextpage", 0))
            self.titles.append("عرض المزيد: الصفحة التالية (PageDown) (الأسئلة من %d إلى %d، المتبقي %d)"
                               % (end + 1, min(end + PAGE_SIZE, total), total - end))
        return p

    def refill(self, select_kind="", select_id=0, announce=True):
        self.items, self.titles, self.cur_nums = [], [], []
        if self.in_results:
            p = self.add_paged("q", self.res_nums, self.res_title)
        elif self.in_favs:
            by = {q.aid: q.num for q in self.ix.qs}
            fn = [by[f["a"]] for f in self.favs.list if f["a"] in by]
            p = self.add_paged("fav", fn, "المفضلة")
        elif not self.stack:
            p = "الأقسام الرئيسية"
            self.items.append(("favlist", 0))
            self.titles.append("المفضلة (%d)" % len(self.favs.list))
            self.items.append(("download", 0))
            self.titles.append("تحميل أقسام للأوفلاين (F6)")
            for k, t in (("search", "بحث في الفتاوى (F3)"), ("assist", "المساعد: اسأل بصيغة عادية (F5)"),
                         ("manage", "إدارة أسئلة من اختياري: إضافة سؤال أو تصنيف (F7)"),
                         ("history", "السجل: آخر الفتاوى اللي فتحتها (Ctrl+H)"), ("daily", "فتوى اليوم (Ctrl+D)"),
                         ("settings", "الإعدادات وحجم الخط")):
                self.items.append((k, 0))
                self.titles.append(t)
            for nid in self.ix.roots:
                self.add_node(nid)
        else:
            p = " > ".join(self.ix.nodes[i].title for i in self.stack)
            n = self.ix.nodes[self.stack[-1]]
            for cid in n.children:
                self.add_node(cid)
            qs = self.only_stored(n.q) if self.cfg["offline"] else n.q
            p = self.add_paged("q", qs, p)
        self.path.set_text(p)
        self.set_title_text()
        self.store.clear()
        for t in self.titles:
            self.store.append([t])
        idx = 0
        for i, e in enumerate(self.items):
            if e[0] == select_kind and e[1] == select_id:
                idx = i
        if self.items:
            self.set_cursor(idx)
        if announce:
            self.say("%s: %d عنصر" % (p, len(self.items)))

    def set_cursor(self, i):
        if 0 <= i < len(self.items):
            path = Gtk.TreePath.new_from_indices([i])
            self.tv.set_cursor(path, None, False)
            self.tv.scroll_to_cell(path, None, False, 0, 0)

    def cur(self):
        path, _c = self.tv.get_cursor()
        if path is None:
            return None
        i = path.get_indices()[0]
        return self.items[i] if 0 <= i < len(self.items) else None

    def first_question_index(self):
        for i, x in enumerate(self.items):
            if x[0] in ("q", "fav"):
                return i
        return 0

    def total_pages(self):
        return max(1, (len(self.cur_nums) + PAGE_SIZE - 1) // PAGE_SIZE)

    def goto_page(self, p, local_sel=-1):
        if not self.cur_nums:
            return
        tp = self.total_pages()
        if p < 0 or p >= tp:
            self.say("دي أول صفحة" if p < 0 else "دي آخر صفحة")
            Gdk.beep()
            return
        self.page = p
        self.refill(announce=False)
        idx = self.first_question_index()
        if local_sel >= 0:
            for i, x in enumerate(self.items):
                if x[0] in ("q", "fav") and x[1] == self.cur_nums[local_sel]:
                    idx = i
        self.set_cursor(idx)
        self.say("صفحة %d من %d" % (p + 1, tp))

    def type_digit(self, d):
        if not self.cur_nums:
            self.say("القايمة دي مفيهاش أسئلة مرقمة. افتح قسم فيه أسئلة، أو اضغط Ctrl+G واكتب الرقم العام")
            return
        now = time.time()
        if now - self.typed_at > 1.5:
            self.typed = ""
        self.typed_at = now
        self.typed += d
        n = int(self.typed)
        if n < 1 or n > len(self.cur_nums):
            self.typed = d
            n = int(d)
            if n < 1 or n > len(self.cur_nums):
                self.say("مفيش سؤال بالرقم ده في القايمة. الأرقام من 1 إلى %d" % len(self.cur_nums))
                return
        pg = (n - 1) // PAGE_SIZE
        if pg != self.page:
            self.goto_page(pg, n - 1)
            return
        for i, x in enumerate(self.items):
            if x[0] in ("q", "fav") and x[1] == self.cur_nums[n - 1]:
                self.set_cursor(i)
                self.say("سؤال %d" % n)
                return

    # ---------------------------------------------------------------- keys
    def on_key(self, w, ev):
        k = Gdk.keyval_name(ev.keyval) or ""
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        alt = bool(ev.state & Gdk.ModifierType.MOD1_MASK)
        if self.ix is None:
            return False
        if k == "F1":
            self.info(HELP + ". الأرقام: اكتب رقم السؤال في خانة رقم السؤال واضغط Enter. جوه الفتوى: Tab للأزرار و Esc للإغلاق.")
            return True
        if k == "F9":
            txt = "\n".join(F.DIAG[-40:]) or "مفيش حاجة مسجلة لسه"
            self.info("تشخيص (في الذاكرة بس، ومفيش ملفات سجل):\n" + txt)
            return True
        if k == "F8":
            self.cycle_source()
            return True
        if k == "F4":
            self.open_favs()
            return True
        if k == "F3":
            self.search_dialog(False)
            return True
        if k == "F5":
            self.search_dialog(True)
            return True
        if k == "F2":
            self.toggle_mode()
            return True
        if k == "F6":
            self.download_dialog()
            return True
        if k == "F7":
            self.manage_custom()
            return True
        if ctrl and not alt:
            kl = k.lower()
            if kl == "h":
                self.show_history()
                return True
            if kl == "d":
                self.daily_open()
                return True
            if kl == "g":
                self.num.grab_focus()
                return True
            if kl == "q":
                self.close()
                return True
        return False

    def on_list_key(self, w, ev):
        k = Gdk.keyval_name(ev.keyval) or ""
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        if not ctrl and (k in "0123456789" and len(k) == 1):
            self.type_digit(k)
            return True
        if not ctrl and k.startswith("KP_") and k[3:].isdigit():
            self.type_digit(k[3:])
            return True
        if k in ("Page_Down", "Next"):
            self.goto_page(self.page + 1)
            return True
        if k in ("Page_Up", "Prior"):
            self.goto_page(self.page - 1)
            return True
        if k in ("Return", "KP_Enter"):
            self.enter()
            return True
        if k in ("BackSpace", "Escape"):
            self.up()
            return True
        if k in ("f", "F") and not ctrl:
            self.toggle_fav_current()
            return True
        return False

    def on_num_key(self, w, ev):
        k = Gdk.keyval_name(ev.keyval) or ""
        if k in ("Return", "KP_Enter"):
            self.jump()
            return True
        if k == "BackSpace" and not self.num.get_text():
            self.up()
            self.tv.grab_focus()
            return True
        if k == "Down":
            self.tv.grab_focus()
            return True
        return False

    # ---------------------------------------------------------------- navigation
    def enter(self):
        e = self.cur()
        if not e:
            return
        kind, eid = e
        if kind in ("nextpage", "prevpage"):
            self.page += 1 if kind == "nextpage" else -1
            self.refill()
            self.set_cursor(self.first_question_index())
        elif kind == "download":
            self.download_dialog()
        elif kind == "search":
            self.search_dialog(False)
        elif kind == "assist":
            self.search_dialog(True)
        elif kind == "manage":
            self.manage_custom()
        elif kind == "history":
            self.show_history()
        elif kind == "daily":
            self.daily_open()
        elif kind == "settings":
            self.settings_dialog()
        elif kind == "favlist":
            self.in_favs = True
            self.page = 0
            self.refill()
        elif kind == "node":
            self.stack.append(eid)
            self.page = 0
            self.refill()
        elif kind in ("q", "fav"):
            lst = self.cur_nums
            pos = lst.index(eid) if eid in lst else 0
            self.open_q(lst, pos, kind == "q")

    def up(self):
        self.page = 0
        if self.in_results:
            self.in_results = False
            self.refill()
        elif self.in_favs:
            self.in_favs = False
            self.refill("favlist", 0)
        elif self.stack:
            last = self.stack.pop()
            self.refill("node", last)

    def open_favs(self):
        self.in_favs = True
        self.in_results = False
        self.page = 0
        self.refill(announce=False)
        if not self.items:
            self.say("المفضلة فاضية لسه. اقف على سؤال واضغط حرف F عشان تضيفه")
        else:
            self.say("المفضلة: %d فتوى" % len(self.items))
        self.tv.grab_focus()

    def show_results(self, title, nums):
        self.in_results = True
        self.res_title = title
        self.res_nums = nums
        self.in_favs = False
        self.page = 0
        self.refill()
        self.tv.grab_focus()

    def show_history(self):
        nums = self.hist.nums(self.ix)
        if not nums:
            self.info("السجل فاضي. هتظهر هنا آخر الفتاوى اللي فتحتها.")
            return
        self.show_results("السجل: آخر %d فتوى فتحتها" % len(nums), nums)

    def daily_open(self):
        cands = [q.num for q in self.ix.qs if q.aid >= 0 and not (self.cfg["offline"] and not F.is_stored(q.aid))]
        n = F.daily_fatwa(cands, time.time())
        if not n:
            self.info("مفيش فتاوى متاحة. في الأوفلاين لازم تحمّل أقسام الأول (F6).")
            return
        self.open_q([n], 0, False)

    def jump(self):
        s = F.arabic_digits(self.num.get_text()).strip()
        if not s.isdigit():
            self.say("اكتب رقم السؤال بالأرقام")
            return
        n = int(s)
        if self.ix.by_number(n) is None:
            self.say("مفيش سؤال بالرقم ده. الأرقام من 1 إلى %d" % len(self.ix.qs))
            return
        self.num.set_text("")
        self.open_q(list(range(1, len(self.ix.qs) + 1)), n - 1, False)

    def toggle_fav_current(self):
        e = self.cur()
        if not e or e[0] not in ("q", "fav"):
            self.say("اختار سؤال الأول")
            return
        q = self.ix.by_number(e[1])
        if q.aid < 0:
            self.say("الأسئلة اللي كتبتها بنفسك ما بتتضافش للمفضلة")
            return
        added = self.favs.toggle(q)
        self.say(("اتضاف للمفضلة: سؤال %d" if added else "اتشال من المفضلة: سؤال %d") % q.num)
        if self.in_favs:
            path, _c = self.tv.get_cursor()
            i = path.get_indices()[0] if path else 0
            self.refill(announce=False)
            if self.items:
                self.set_cursor(min(i, len(self.items) - 1))

    # ---------------------------------------------------------------- source and mode
    def on_src_changed(self, cb):
        if self.setting or self.ix is None:
            return
        self.set_source(cb.get_active())
        self.say("المصدر الآن: " + SOURCE_NAMES[cb.get_active()])

    def set_source(self, idx):
        if idx >= 1 and self.baz_ix is None:
            self.say("بجهز فهرس ابن باز")
            r, err = self.run_blocking(F.load_baz_index)
            if err:
                self.info("مش قادر أجهز فهرس ابن باز: %s" % err)
                self.setting = True
                self.src_cb.set_active(0)
                self.setting = False
                return
            self.baz_ix = r
        if idx == 1:
            self.ix = self.baz_ix
        elif idx == 2:
            if self.merged_ix is None:
                self.merged_ix = F.merge_indexes(self.islam_ix, self.baz_ix)
            self.ix = self.merged_ix
        else:
            self.ix = self.islam_ix
        if idx >= 1 and not self.baz_note:
            self.baz_note = True
            self.info(F.BAZ_NOTICE)
        self.stack, self.page = [], 0
        self.in_favs = self.in_results = False
        self.refill()
        self.tv.grab_focus()

    def cycle_source(self):
        nxt = (self.src_cb.get_active() + 1) % 3
        self.setting = True
        self.src_cb.set_active(nxt)
        self.setting = False
        self.set_source(nxt)
        self.say("المصدر الآن: " + SOURCE_NAMES[nxt])

    def on_mode_changed(self, cb):
        if self.setting or self.ix is None:
            return
        off = cb.get_active() == 1
        if off != self.cfg["offline"]:
            self.cfg["offline"] = off
            F.save_config(self.cfg)
            self.page = 0
            self.refill(announce=False)
            self.say("الوضع الآن: " + self.mode_name())

    def toggle_mode(self):
        self.cfg["offline"] = not self.cfg["offline"]
        F.save_config(self.cfg)
        self.setting = True
        self.mode_cb.set_active(1 if self.cfg["offline"] else 0)
        self.setting = False
        self.page = 0
        self.refill(announce=False)
        if self.cfg["offline"]:
            self.info("الوضع الآن: أوفلاين. بيعرض بس الفتاوى المحفوظة على الجهاز (عددها %d)." % F.stored_count())
        else:
            self.info("الوضع الآن: أونلاين. الفتاوى بتتجاب من الموقع وما بتتخزنش.")

    def rebuild_after_custom(self):
        self.islam_ix.rebuild_custom()
        self.merged_ix = None
        if self.src_cb.get_active() == 2 and self.baz_ix is not None:
            self.merged_ix = F.merge_indexes(self.islam_ix, self.baz_ix)
            self.ix = self.merged_ix
        elif self.src_cb.get_active() == 0:
            self.ix = self.islam_ix

    # ---------------------------------------------------------------- fatwa text and viewer
    def text_of(self, q):
        if q.aid < 0:
            return F.custom_text(q.aid)
        if self.cfg["offline"]:
            t = F.load_stored(q.aid)
            if t is None:
                self.info("الفتوى دي مش محفوظة على الجهاز. اضغط F2 للرجوع للأونلاين، أو افتحها أونلاين واضغط حفظ للأوفلاين.")
            return t
        self.say("جاري التحميل")
        self.set_title(APP_TITLE + " - جاري التحميل")
        t, err = self.run_blocking(lambda: F.fetch_answer(q))
        self.set_title_text()
        if err:
            F.diag("fetch %d failed: %s" % (q.aid, err))
            st = F.load_stored(q.aid)
            if st:
                return "(ما قدرتش أجيب من الموقع، دي النسخة المحفوظة)\n\n" + st
            self.info("ما قدرتش أفتح الفتوى من الموقع: %s. اتأكد من الإنترنت، أو اضغط F2 للأوفلاين." % err)
            return None
        return t

    def open_q(self, lst, pos, section_list):
        while 0 <= pos < len(lst):
            q = self.ix.by_number(lst[pos])
            txt = self.text_of(q)
            if txt is None:
                return
            self.hist.add(q)
            local = pos + 1 if section_list else 0
            mv = self.show_fatwa(q, txt, local, pos > 0, pos < len(lst) - 1)
            if mv == R_NEXT:
                pos += 1
            elif mv == R_PREV:
                pos -= 1
            else:
                if mv in (R_REFRESH, R_DELETED):
                    self.rebuild_after_custom()
                    self.refill(announce=False)
                return

    def font_size(self):
        return self.cfg["font"] if self.cfg["font"] >= 8 else 12

    def show_fatwa(self, q, txt, local, has_prev, has_next):
        dlg = Gtk.Dialog(title=self.title_for(q, local), transient_for=self, modal=True)
        dlg.set_default_size(760, 600)
        nt = F.get_note(q.aid)
        if nt:
            txt += "\n\nملاحظتي:\n" + nt
        tv = Gtk.TextView()
        tv.set_editable(False)
        tv.set_cursor_visible(True)
        tv.set_wrap_mode(Gtk.WrapMode.WORD)
        tv.get_buffer().set_text(txt)
        tv.modify_font(Pango.FontDescription("Sans %d" % self.font_size()))
        tv.get_accessible().set_name("نص الفتوى")
        tv.connect("key-press-event", lambda w, ev: (dlg.response(Gtk.ResponseType.CANCEL) or True)
                   if (Gdk.keyval_name(ev.keyval) == "BackSpace") else False)
        sw = Gtk.ScrolledWindow()
        sw.set_vexpand(True)
        sw.add(tv)
        box = dlg.get_content_area()
        box.pack_start(sw, True, True, 0)
        grid = Gtk.Grid(column_spacing=6, row_spacing=6)
        box.pack_start(grid, False, False, 0)
        buttons = []

        def fav_text():
            return "إزالة من المفضلة" if self.favs.has(q.aid) else "إضافة للمفضلة"

        def save_text():
            return "حذف النسخة المحفوظة" if F.load_stored(q.aid) is not None and q.aid > 0 else "حفظ للأوفلاين"

        def add(text, cb):
            b = Gtk.Button(label=text)
            b.connect("clicked", lambda w: cb(w))
            buttons.append(b)
            return b

        def b_num(w):
            if local > 0:
                self.info("ده سؤال رقم %d في القسم، والرقم العام %d من %d" % (local, q.num, len(self.ix.qs)), dlg)
            else:
                self.info("الرقم العام %d من %d" % (q.num, len(self.ix.qs)), dlg)

        def b_note(w):
            cur = F.get_note(q.aid)
            r = self.prompt_multi(dlg, "ملاحظتي على الفتوى", "اكتب ملاحظتك:", cur)
            if r is None:
                return
            try:
                F.save_note(q.aid, r)
            except Exception as e:
                self.info("ما قدرتش أحفظ الملاحظة: %s" % e, dlg)
                return
            self.info("اتحفظت ملاحظتك. هتظهر في آخر الفتوى لما تفتحها تاني.", dlg)

        def b_export(w):
            try:
                p = F.export_text("فتوى %d.txt" % q.num, txt)
            except Exception as e:
                self.info("ما قدرتش أصدّر: %s" % e, dlg)
                return
            self.info("اتصدّرت الفتوى في الملف: " + p, dlg)

        def b_copy(w):
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(txt, -1)
            self.info("تم نسخ الفتوى", dlg)

        def b_browser(w):
            if self.cfg["offline"]:
                self.info("فتح المتصفح محتاج إنترنت. الرابط في آخر الفتوى.", dlg)
                return
            try:
                subprocess.Popen(["xdg-open", F.answer_url(q.aid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.say("فتحت الصفحة في المتصفح")
            except Exception as e:
                self.info("ما قدرتش أفتح المتصفح: %s" % e, dlg)

        def b_fav(w):
            if q.aid < 0:
                self.info("الأسئلة اللي كتبتها بنفسك ما بتتضافش للمفضلة. هي أصلا في قسم أسئلة من اختياري.", dlg)
                return
            added = self.favs.toggle(q)
            w.set_label(fav_text())
            self.info("اتضافت للمفضلة (الرابط والعنوان). لو عايز النص كامل أوفلاين اضغط حفظ للأوفلاين." if added
                      else "اتشالت من المفضلة", dlg)

        def b_save(w):
            if q.aid < 0:
                self.info("سؤالك محفوظ على جهازك أصلا.", dlg)
                return
            if F.load_stored(q.aid) is not None:
                F.delete_stored(q.aid)
                w.set_label(save_text())
                self.info("اتحذفت النسخة المحفوظة", dlg)
                return
            try:
                F.save_stored(q.aid, txt)
            except Exception as e:
                self.info("ما قدرتش أحفظ: %s" % e, dlg)
                return
            w.set_label(save_text())
            self.info("اتحفظت الفتوى على الجهاز، وتفتح في وضع الأوفلاين", dlg)

        add("رقم السؤال", b_num)
        add("ملاحظتي", b_note)
        add("تصدير لملف", b_export)
        add("نسخ الفتوى", b_copy)
        add("عرض في المتصفح", b_browser)
        add(fav_text(), b_fav)
        add(save_text(), b_save)
        if q.aid < 0:
            cid = -q.aid

            def b_edit(w):
                c = F.find_custom(cid)
                if c and self.edit_question(dlg, dict(c)):
                    dlg.response(R_REFRESH)

            def b_del(w):
                if self.ask("تحذف السؤال ده نهائي؟", dlg):
                    F.delete_custom(cid)
                    dlg.response(R_DELETED)
            add("تعديل سؤالي", b_edit)
            add("حذف سؤالي", b_del)
        if has_prev:
            add("الفتوى السابقة", lambda w: dlg.response(R_PREV))
        if has_next:
            add("الفتوى التالية", lambda w: dlg.response(R_NEXT))
        add("إغلاق", lambda w: dlg.response(Gtk.ResponseType.CANCEL))
        for i, b in enumerate(buttons):
            grid.attach(b, i % 3, i // 3, 1, 1)
        dlg.show_all()
        tv.grab_focus()
        r = dlg.run()
        dlg.destroy()
        return r

    def title_for(self, q, local):
        if local > 0:
            return "سؤال %d: %s" % (local, q.title)
        return "سؤال %d: %s" % (q.num, q.title)

    # ---------------------------------------------------------------- small dialogs
    def prompt_line(self, owner, title, lab, initial=""):
        d = Gtk.Dialog(title=title, transient_for=owner, modal=True)
        d.add_button("موافق", Gtk.ResponseType.OK)
        d.add_button("إلغاء", Gtk.ResponseType.CANCEL)
        d.set_default_response(Gtk.ResponseType.OK)
        l = Gtk.Label(label=lab, use_underline=True)
        e = Gtk.Entry()
        e.set_text(initial)
        e.set_activates_default(True)
        e.get_accessible().set_name(lab)
        l.set_mnemonic_widget(e)
        d.get_content_area().pack_start(l, False, False, 4)
        d.get_content_area().pack_start(e, False, False, 4)
        d.show_all()
        e.grab_focus()
        r = d.run()
        t = e.get_text().strip()
        d.destroy()
        return t if r == Gtk.ResponseType.OK else None

    def make_text_area(self, name, text, height):
        tv = Gtk.TextView()
        tv.set_wrap_mode(Gtk.WrapMode.WORD)
        tv.get_buffer().set_text(text)
        tv.get_accessible().set_name(name)
        sw = Gtk.ScrolledWindow()
        sw.set_min_content_height(height)
        sw.add(tv)
        return tv, sw

    def prompt_multi(self, owner, title, lab, initial=""):
        d = Gtk.Dialog(title=title, transient_for=owner, modal=True)
        d.set_default_size(600, 380)
        d.add_button("حفظ", Gtk.ResponseType.OK)
        d.add_button("إلغاء", Gtk.ResponseType.CANCEL)
        d.get_content_area().pack_start(label(lab + " (اكتب براحتك، Tab للأزرار، وبعدين زر حفظ)"), False, False, 4)
        tv, sw = self.make_text_area(lab, initial, 250)
        d.get_content_area().pack_start(sw, True, True, 4)
        d.show_all()
        tv.grab_focus()
        r = d.run()
        b = tv.get_buffer()
        t = b.get_text(b.get_start_iter(), b.get_end_iter(), True)
        d.destroy()
        return t if r == Gtk.ResponseType.OK else None

    def choose_from(self, owner, title, lab, names, initial=0):
        d = Gtk.Dialog(title=title, transient_for=owner, modal=True)
        d.add_button("موافق", Gtk.ResponseType.OK)
        d.add_button("إلغاء", Gtk.ResponseType.CANCEL)
        d.set_default_response(Gtk.ResponseType.OK)
        l = Gtk.Label(label=lab, use_underline=True)
        cb = Gtk.ComboBoxText()
        for n in names:
            cb.append_text(n)
        cb.set_active(initial)
        cb.get_accessible().set_name(lab)
        l.set_mnemonic_widget(cb)
        d.get_content_area().pack_start(l, False, False, 4)
        d.get_content_area().pack_start(cb, False, False, 4)
        d.show_all()
        cb.grab_focus()
        r = d.run()
        i = cb.get_active()
        d.destroy()
        return i if r == Gtk.ResponseType.OK else None

    # ---------------------------------------------------------------- search and assistant
    def scope_nums(self, kind):
        ix = self.ix
        if kind == 1:
            if self.stack:
                nums = ix.subtree_q(self.stack[-1])
                name = ix.nodes[self.stack[-1]].title
            else:
                name, nums = "كل الفتاوى", [q.num for q in ix.qs]
        elif kind == 2:
            name = "المحفوظ على الجهاز"
            nums = [q.num for q in ix.qs if q.aid > 0 and F.is_stored(q.aid)]
        elif kind == 3:
            name = F.CUSTOM_NAME
            nums = ix.subtree_q(F.NODE_CUSTOM) if F.NODE_CUSTOM in ix.nodes else []
        else:
            name, nums = "كل الفتاوى", [q.num for q in ix.qs]
        if self.cfg["offline"] and kind != 3:
            nums = self.only_stored(nums)
            name += " (المحفوظ فقط، أوفلاين)"
        return nums, name

    def search_dialog(self, assist):
        title = "المساعد" if assist else "بحث"
        intro = ("اكتب سؤالك بصيغة عادية، وهرتبلك الفتاوى الأقرب لسؤالك (من غير ما ألف إجابة من عندي):" if assist
                 else "اكتب جزء من عنوان السؤال أو من نصه:")
        cur_scope = "القسم الحالي"
        if self.stack:
            cur_scope = "القسم الحالي: " + self.ix.nodes[self.stack[-1]].title
        d = Gtk.Dialog(title=title, transient_for=self, modal=True)
        d.add_button("بحث", Gtk.ResponseType.OK)
        d.add_button("إلغاء", Gtk.ResponseType.CANCEL)
        d.set_default_response(Gtk.ResponseType.OK)
        area = d.get_content_area()
        area.set_spacing(4)
        area.pack_start(label(intro), False, False, 0)
        qe = Gtk.Entry()
        qe.set_activates_default(True)
        qe.get_accessible().set_name("نص البحث")
        area.pack_start(qe, False, False, 0)

        def combo(lab, items):
            l = Gtk.Label(label=lab, use_underline=True)
            l.set_xalign(0)
            cb = Gtk.ComboBoxText()
            for n in items:
                cb.append_text(n)
            cb.set_active(0)
            cb.get_accessible().set_name(lab.replace("_", ""))
            l.set_mnemonic_widget(cb)
            area.pack_start(l, False, False, 0)
            area.pack_start(cb, False, False, 0)
            return cb
        scope_cb = combo("_مكان البحث:", ["كل الفتاوى", cur_scope, "المحفوظ على الجهاز فقط", F.CUSTOM_NAME])
        modes = ["ترتيب حسب الصلة (أي كلمة)"] if assist else ["كل الكلمات لازم تظهر", "ترتيب حسب الصلة (أي كلمة)"]
        mode_cb = combo("_طريقة البحث:", modes)
        dl = Gtk.CheckButton(label="حمّل النص الكامل للفتاوى الناقصة في النطاق ده الأول (عشان البحث يشمل نص السؤال والجواب، بياخد وقت)")
        area.pack_start(dl, False, False, 0)
        d.show_all()
        qe.grab_focus()
        while True:
            r = d.run()
            if r != Gtk.ResponseType.OK:
                d.destroy()
                return
            if not qe.get_text().strip():
                self.info("اكتب كلمة للبحث", d)
                continue
            break
        query = qe.get_text().strip()
        kind = scope_cb.get_active()
        mode = "rank" if (assist or mode_cb.get_active() == 1) else "all"
        want_dl = dl.get_active()
        d.destroy()
        nums, scope_name = self.scope_nums(kind)
        if want_dl and not self.cfg["offline"]:
            nq = [n for n in nums if self.ix.qs[n - 1].aid > 0 and not F.is_stored(self.ix.qs[n - 1].aid)]
            if nq:
                msg = "هيتحمل %d فتوى، %s على جهازك، وبياخد تقريبا %d دقيقة (تقدر توقفه). بعد كده البحث هيشمل النص الكامل. تكمل؟" % (
                    len(nq), F.size_text(len(nq)), len(nq) // 200 + 1)
                if self.ask(msg):
                    self.run_download(self, nq)
                    self.refill(announce=False)
        self.say("جاري البحث...")
        res, err = self.run_blocking(lambda: self.ix.search(query, nums, mode, True))
        if err:
            self.info("فشل البحث: %s" % err)
            return
        note = ""
        if not res and mode == "all":
            res = self.ix.search(query, nums, "rank", True)
            if res:
                note = " (مفيش فتوى فيها كل الكلمات، فرتبت حسب الصلة)"
        if not res:
            self.info("مفيش نتايج لـ %s في %s" % (query, scope_name))
            return
        res = res[:3000]
        stored = sum(1 for n in nums if self.ix.qs[n - 1].aid < 0 or F.is_stored(self.ix.qs[n - 1].aid))
        if stored >= len(nums):
            cover = "البحث في العناوين والنص الكامل لكل %d فتوى" % len(nums)
        else:
            cover = "البحث في العناوين لكل %d فتوى، وفي النص الكامل لـ %d محفوظة" % (len(nums), stored)
        self.show_results("%s عن %s في %s: %d نتيجة%s. %s" % (title, query, scope_name, len(res), note, cover), res)

    # ---------------------------------------------------------------- custom questions
    def cat_names(self):
        return ["بدون تصنيف"] + [c["name"] for c in F.CUSTOM["cats"]]

    def cat_id_by_index(self, i):
        return 0 if i <= 0 or i > len(F.CUSTOM["cats"]) else F.CUSTOM["cats"][i - 1]["id"]

    def cat_index_by_id(self, cid):
        for i, c in enumerate(F.CUSTOM["cats"]):
            if c["id"] == cid:
                return i + 1
        return 0

    def edit_question(self, owner, cq):
        d = Gtk.Dialog(title="تعديل سؤال" if cq.get("id") else "إضافة سؤال", transient_for=owner, modal=True)
        d.set_default_size(700, 560)
        d.add_button("حفظ", Gtk.ResponseType.OK)
        d.add_button("إلغاء", Gtk.ResponseType.CANCEL)
        area = d.get_content_area()
        area.set_spacing(4)
        area.pack_start(label("عنوان السؤال:"), False, False, 0)
        tl = Gtk.Entry()
        tl.set_text(cq.get("title", ""))
        tl.get_accessible().set_name("عنوان السؤال")
        area.pack_start(tl, False, False, 0)
        area.pack_start(label("التصنيف:"), False, False, 0)
        cb = Gtk.ComboBoxText()
        for n in self.cat_names():
            cb.append_text(n)
        cb.set_active(self.cat_index_by_id(cq.get("cat", 0)))
        cb.get_accessible().set_name("التصنيف")
        area.pack_start(cb, False, False, 0)
        area.pack_start(label("نص السؤال (اختياري):"), False, False, 0)
        te, sw1 = self.make_text_area("نص السؤال", cq.get("q", ""), 110)
        area.pack_start(sw1, True, True, 0)
        area.pack_start(label("الجواب:"), False, False, 0)
        ta, sw2 = self.make_text_area("الجواب", cq.get("a", ""), 170)
        area.pack_start(sw2, True, True, 0)
        d.show_all()
        tl.grab_focus()

        def txt(tv):
            b = tv.get_buffer()
            return b.get_text(b.get_start_iter(), b.get_end_iter(), True)
        while True:
            r = d.run()
            if r != Gtk.ResponseType.OK:
                d.destroy()
                return False
            if not tl.get_text().strip() or not txt(ta).strip():
                self.info("لازم عنوان وجواب", d)
                continue
            break
        cq["title"] = tl.get_text().strip()
        cq["q"] = txt(te)
        cq["a"] = txt(ta)
        cq["cat"] = self.cat_id_by_index(cb.get_active())
        cq.setdefault("id", 0)
        d.destroy()
        try:
            F.add_or_edit_custom(cq)
        except Exception as e:
            self.info("ما قدرتش أحفظ الملف: %s" % e, owner)
            return False
        self.rebuild_after_custom()
        return True

    def manage_custom(self):
        d = Gtk.Dialog(title="إدارة أسئلة من اختياري", transient_for=self, modal=True)
        d.set_default_size(700, 480)
        area = d.get_content_area()
        area.pack_start(label("أسئلتك اللي كتبتها بنفسك. محفوظة على جهازك بس، وبتشتغل أونلاين وأوفلاين وبتظهر في البحث."), False, False, 4)
        st = Gtk.ListStore(str, int)
        tv = Gtk.TreeView(model=st)
        tv.set_headers_visible(False)
        tv.append_column(Gtk.TreeViewColumn("أسئلتي", Gtk.CellRendererText(), text=0))
        tv.get_accessible().set_name("أسئلتي")
        sw = Gtk.ScrolledWindow()
        sw.set_vexpand(True)
        sw.add(tv)
        area.pack_start(sw, True, True, 4)

        def reload(sel=0):
            st.clear()
            cn = {0: "بدون تصنيف"}
            for c in F.CUSTOM["cats"]:
                cn[c["id"]] = c["name"]
            for i, c in enumerate(F.CUSTOM["qs"]):
                st.append(["%d: %s (%s)" % (i + 1, c["title"], cn.get(c["cat"], "بدون تصنيف")), c["id"]])
            if len(st):
                tv.set_cursor(Gtk.TreePath.new_from_indices([min(sel, len(st) - 1)]), None, False)
            d.set_title("إدارة أسئلة من اختياري: %d سؤال، %d تصنيف" % (len(F.CUSTOM["qs"]), len(F.CUSTOM["cats"])))

        def sel_id():
            path, _c = tv.get_cursor()
            if path is None:
                self.info("اختار سؤال من القايمة الأول", d)
                return None
            return st[path][1]

        def cur_idx():
            path, _c = tv.get_cursor()
            return path.get_indices()[0] if path else 0

        def b_add(w):
            if self.edit_question(d, {"id": 0, "cat": 0, "title": "", "q": "", "a": ""}):
                reload(10 ** 6)

        def b_edit(w):
            i = sel_id()
            c = F.find_custom(i) if i else None
            if c and self.edit_question(d, dict(c)):
                reload(cur_idx())

        def b_del(w):
            i = sel_id()
            if i and self.ask("تحذف السؤال ده نهائي؟", d):
                F.delete_custom(i)
                self.rebuild_after_custom()
                reload(cur_idx())

        def b_addcat(w):
            name = self.prompt_line(d, "إضافة تصنيف", "اسم التصنيف الجديد:")
            if not name:
                return
            F.add_cat(name)
            self.rebuild_after_custom()
            reload(cur_idx())
            self.info("اتضاف التصنيف: " + name, d)

        def cat_action(kind):
            names = self.cat_names()[1:]
            if not names:
                self.info("مفيش تصنيفات لسه", d)
                return
            idx = self.choose_from(d, "اختار التصنيف", "_التصنيف:", names)
            if idx is None:
                return
            cid = self.cat_id_by_index(idx + 1)
            if kind == "rename":
                name = self.prompt_line(d, "تغيير الاسم", "الاسم الجديد:", names[idx])
                if not name:
                    return
                F.rename_cat(cid, name)
            else:
                if not self.ask("هتحذف التصنيف، وأسئلته هتفضل موجودة تحت بدون تصنيف. تكمل؟", d):
                    return
                F.delete_cat(cid)
            self.rebuild_after_custom()
            reload(cur_idx())

        def b_export(w):
            parts = []
            for i, c in enumerate(F.CUSTOM["qs"]):
                parts.append("%d) %s\n\nنص السؤال: %s\n\nالجواب:\n%s\n\n----------\n\n" % (i + 1, c["title"], c.get("q", ""), c["a"]))
            try:
                p = F.export_text("أسئلة من اختياري.txt", "".join(parts))
            except Exception as e:
                self.info("ما قدرتش أصدّر: %s" % e, d)
                return
            self.info("اتصدّرت في: " + p, d)

        grid = Gtk.Grid(column_spacing=6, row_spacing=6)
        area.pack_start(grid, False, False, 4)
        specs = [("إضافة سؤال", b_add), ("تعديل", b_edit), ("حذف السؤال", b_del), ("إضافة تصنيف", b_addcat),
                 ("تغيير اسم تصنيف", lambda w: cat_action("rename")), ("حذف تصنيف", lambda w: cat_action("delete")),
                 ("تصدير أسئلتي لملف", b_export), ("إغلاق", lambda w: d.response(Gtk.ResponseType.CANCEL))]
        for i, (t, cb) in enumerate(specs):
            b = Gtk.Button(label=t)
            b.connect("clicked", lambda w, cb=cb: cb(w))
            grid.attach(b, i % 4, i // 4, 1, 1)
        reload()
        d.show_all()
        tv.grab_focus()
        d.run()
        d.destroy()
        self.refill(announce=False)

    # ---------------------------------------------------------------- settings
    def settings_dialog(self):
        names = [str(s) for s in FONT_SIZES]
        cur = FONT_SIZES.index(self.font_size()) if self.font_size() in FONT_SIZES else 1
        i = self.choose_from(self, "الإعدادات", "حجم _خط الفتوى:", names, cur)
        if i is not None:
            self.cfg["font"] = FONT_SIZES[i]
            F.save_config(self.cfg)
            self.say("حجم الخط بقى %d" % self.cfg["font"])

    # ---------------------------------------------------------------- offline download
    def build_rows(self):
        rows = []

        def rec(nid, path):
            n = self.ix.nodes[nid]
            p = n.title if not path else path + " > " + n.title
            rows.append({"id": nid, "label": "%s (%d سؤال)" % (p, n.total), "checked": False})
            for c in n.children:
                rec(c, p)
        for r in self.ix.roots:
            rec(r, "")
        return rows

    def selection(self, rows):
        seen, new_q, allc = set(), [], 0
        for r in rows:
            if not r["checked"]:
                continue
            for q in self.ix.subtree_q(r["id"]):
                if q in seen:
                    continue
                seen.add(q)
                allc += 1
                x = self.ix.by_number(q)
                if x and not F.is_stored(x.aid):
                    new_q.append(q)
        return new_q, allc

    def download_dialog(self):
        if self.cfg["offline"]:
            self.info("التحميل محتاج إنترنت. اضغط F2 للرجوع للوضع الأونلاين الأول.")
            return
        rows = self.build_rows()
        d = Gtk.Dialog(title="تحميل أقسام", transient_for=self, modal=True)
        d.set_default_size(700, 520)
        area = d.get_content_area()
        area.pack_start(label("اختار الأقسام بالمسافة (علامة صح)، وبعدين اضغط تحميل:"), False, False, 4)
        st = Gtk.ListStore(bool, str)
        for r in rows:
            st.append([False, r["label"]])
        tv = Gtk.TreeView(model=st)
        tv.set_headers_visible(False)
        tv.set_enable_search(False)
        tog = Gtk.CellRendererToggle()
        tv.append_column(Gtk.TreeViewColumn("محدد", tog, active=0))
        tv.append_column(Gtk.TreeViewColumn("القسم", Gtk.CellRendererText(), text=1))
        tv.get_accessible().set_name("الأقسام")
        sw = Gtk.ScrolledWindow()
        sw.set_vexpand(True)
        sw.add(tv)
        area.pack_start(sw, True, True, 4)
        sum_l = label("المحدد: ولا قسم")
        area.pack_start(sum_l, False, False, 4)

        def summary():
            nq, allc = self.selection(rows)
            if allc == 0:
                return "المحدد: ولا قسم"
            return "المحدد: %d سؤال، الجديد منهم %d، %s" % (allc, len(nq), F.size_text(len(nq)))

        def refresh(speak=False):
            t = summary()
            sum_l.set_text(t)
            d.set_title("تحميل أقسام. " + t)
            if speak:
                self.say(t)

        def set_row(i, v, speak=True):
            rows[i]["checked"] = v
            st[i][0] = v
            refresh()
            if speak:
                self.say(("محدد. " if v else "غير محدد. ") + summary())

        def toggle_cur():
            path, _c = tv.get_cursor()
            if path is not None:
                i = path.get_indices()[0]
                set_row(i, not rows[i]["checked"])

        tog.connect("toggled", lambda c, p: set_row(int(p), not rows[int(p)]["checked"]))

        def on_key(w, ev):
            if Gdk.keyval_name(ev.keyval) == "space":
                toggle_cur()
                return True
            if Gdk.keyval_name(ev.keyval) == "BackSpace":
                d.response(Gtk.ResponseType.CANCEL)
                return True
            return False
        tv.connect("key-press-event", on_key)

        def b_start(w):
            nq, allc = self.selection(rows)
            if allc == 0:
                self.info("اختار قسم واحد على الأقل بالمسافة", d)
                return
            if not nq:
                self.info("كل الأسئلة في الأقسام المحددة محفوظة بالفعل", d)
                return
            msg = "هتتحمل %d فتوى، %s على جهازك. بياخد وقت (تقريبا %d دقيقة) وتقدر توقفه وتكمل بعدين. تكمل؟" % (
                len(nq), F.size_text(len(nq)), len(nq) // 200 + 1)
            if not self.ask(msg, d):
                return
            self.run_download(d, nq)
            refresh()

        def b_all(v):
            for i in range(len(rows)):
                rows[i]["checked"] = v
                st[i][0] = v
            refresh(True)
        grid = Gtk.Grid(column_spacing=6, row_spacing=6)
        area.pack_start(grid, False, False, 4)
        specs = [("تحميل", b_start), ("تحديد الكل", lambda w: b_all(True)), ("إلغاء الكل", lambda w: b_all(False)),
                 ("قراءة المحدد", lambda w: self.info(summary(), d)), ("إغلاق", lambda w: d.response(Gtk.ResponseType.CANCEL))]
        for i, (t, cb) in enumerate(specs):
            b = Gtk.Button(label=t)
            b.connect("clicked", lambda w, cb=cb: cb(w))
            grid.attach(b, i % 5, 0, 1, 1)
        d.show_all()
        tv.grab_focus()
        d.run()
        d.destroy()
        self.page = 0
        self.refill(announce=False)

    def run_download(self, owner, nums):
        d = Gtk.Dialog(title="جاري التحميل", transient_for=owner, modal=True)
        d.set_default_size(560, 260)
        tv, sw = self.make_text_area("حالة التحميل", "بدأ التحميل...", 140)
        tv.set_editable(False)
        d.get_content_area().pack_start(sw, True, True, 4)
        stop = threading.Event()
        state = {"finished": False, "last": -1}
        stop_btn = Gtk.Button(label="إيقاف")
        close_btn = Gtk.Button(label="إغلاق")
        d.get_action_area().pack_start(stop_btn, False, False, 0)
        d.get_action_area().pack_start(close_btn, False, False, 0)

        def set_text(t):
            tv.get_buffer().set_text(t)

        def on_stop(w):
            stop.set()
            d.set_title("جاري الإيقاف...")
        stop_btn.connect("clicked", on_stop)

        def on_close(w):
            if not state["finished"]:
                stop.set()
            d.response(Gtk.ResponseType.CANCEL)
        close_btn.connect("clicked", on_close)

        def progress(r):
            pct = 100 if r["total"] == 0 else (r["done"] + r["failed"]) * 100 // r["total"]

            def ui():
                set_text("تم تحميل %d من %d (%d%%). فشل: %d" % (r["done"], r["total"], pct, r["failed"]))
                d.set_title("جاري التحميل %d%%" % pct)
                if pct // 10 != state["last"] // 10:
                    state["last"] = pct
                    self.say("%d%%" % pct)
                return False
            GLib.idle_add(ui)

        def work():
            res = F.download(self.ix, nums, stop, progress)

            def fin():
                state["finished"] = True
                if res["aborted"]:
                    t = "الموقع طلب التوقف (%s). وقفت عشان ما أضغطش عليه. اتحمل %d فتوى. جرب بعد شوية." % (res["aborted"], res["done"])
                elif res["stopped"]:
                    t = "اتوقف التحميل. اتحمل %d فتوى، وتقدر تكمل بعدين بنفس الاختيار." % res["done"]
                else:
                    t = "خلص التحميل. اتحمل %d فتوى، فشل %d." % (res["done"], res["failed"])
                set_text(t)
                d.set_title("انتهى التحميل")
                stop_btn.set_sensitive(False)
                self.say(t)
                close_btn.grab_focus()
                return False
            GLib.idle_add(fin)
        threading.Thread(target=work, daemon=True).start()
        d.show_all()
        d.run()
        stop.set()
        d.destroy()


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.win = None

    def do_activate(self):
        if not self.win:
            self.win = Win(self)
        self.win.show_all()
        self.win.present()
        self.win.tv.grab_focus()


def run():
    Gtk.Widget.set_default_direction(Gtk.TextDirection.RTL)
    return App().run([sys.argv[0]])
