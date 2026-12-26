# -*- coding: utf-8 -*-
"""Fatawa core logic (no GUI). Port of the Windows Fatawa11 logic. Data stays in memory or in the user's
data folder (favorites, saved fatwas, own questions, notes, history). No log files."""
import gzip
import html
import json
import math
import os
import re
import threading
import time
import urllib.request

APP = os.path.dirname(os.path.realpath(__file__))
HOME = os.path.expanduser("~")
DATA = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share"), "Fatawa")
STORE = os.path.join(DATA, "store")
for _d in (DATA, STORE):
    os.makedirs(_d, exist_ok=True)

SITE_NAME = "الإسلام سؤال وجواب"
UA = "Mozilla/5.0 (personal fatwa reader)"
BAZ_OFFSET = 10000000
MERGE_ID = 5000000
NODE_QADA, NODE_NAWAZL, NODE_CUSTOM, CAT_BASE = 10001, 10002, 10003, 20000
CUSTOM_NAME = "أسئلة من اختياري"
AVG_STORED_BYTES = 3500
BAZ_KIND_NAMES = ["مجموع الفتاوى", "نور على الدرب", "فتاوى الدروس", "فتاوى الجامع الكبير"]
BAZ_NOTICE = ("المصدر ده بيتجيب من موقع الشيخ ابن باز binbaz.org.sa. المحتوى للاستخدام الشخصي فقط، "
              "وممنوع إعادة نشره أو مشاركته.")

DIAG = []


def diag(m):
    DIAG.append(time.strftime("%H:%M:%S ") + m)
    del DIAG[:-200]


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


# ---------------------------------------------------------------- Arabic search
_STOP_RAW = "ما حكم هل في من علي عن الي هو هي هذا هذه ذلك التي الذي الذين اذا كان كانت يكون لا لم لن ان انا انت نحن هم ثم او و مع بين كيف ماذا لماذا متي اين ايضا قد كل بعض هناك حول عند بعد قبل"


def norm_ar(s):
    out = []
    for r in s.lower():
        o = ord(r)
        if 0x064B <= o <= 0x065F or o == 0x0640 or o == 0x0670:
            continue
        if r in "أإآٱ":
            out.append("ا")
        elif r in "ىئ":
            out.append("ي")
        elif r == "ة":
            out.append("ه")
        elif r == "ؤ":
            out.append("و")
        elif "٠" <= r <= "٩":
            out.append(chr(ord("0") + o - ord("٠")))
        elif ("a" <= r <= "z") or ("0" <= r <= "9") or (0x0621 <= o <= 0x064A):
            out.append(r)
        else:
            out.append(" ")
    return "".join(out)


STOP = set(norm_ar(w) for w in _STOP_RAW.split())


def stem(w):
    for p in ("وبال", "وال", "بال", "كال", "فال", "لل", "ال", "و", "ب", "ل", "ف"):
        if len(w) >= len(p) + 3 and w.startswith(p):
            w = w[len(p):]
            break
    for s in ("ات", "ون", "ين", "ان", "ها", "هم", "ه", "ي", "ا"):
        if len(w) >= len(s) + 3 and w.endswith(s):
            w = w[:-len(s)]
            break
    return w


def tokens(s):
    return [stem(w) for w in norm_ar(s).split() if w not in STOP]


def arabic_digits(s):
    tbl = {}
    for i, c in enumerate("٠١٢٣٤٥٦٧٨٩"):
        tbl[ord(c)] = str(i)
    for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹"):
        tbl[ord(c)] = str(i)
    return s.translate(tbl)


# ---------------------------------------------------------------- virtual sections
QADA_WORDS = ["القاضي", "القضاه", "المحكمه", "المحاكم", "الدعوي القضائيه", "رفع دعوي", "الدعاوي", "البينه", "البينات", "التحكيم", "الحكم القضائي", "القضاء الشرعي", "القضاء العادل", "ولايه القضاء", "تولي القضاء", "منصب القضاء", "اخطاء القضاء", "القضاء بين", "التحاكم", "المدعي عليه", "شهاده الزور", "الشهود في"]
QADA_EXCLUDE = ["قضاء الصلاه", "قضاء الصوم", "القضاء والقدر", "القضاء عليه"]
NAWAZL_WORDS = ["التامين", "شركه التامين", "البنك", "البنوك", "البنكي", "بطاقه الائتمان", "بطاقه ائتمان", "الاسهم", "البورصه", "الفوركس", "بيتكوين", "العملات الرقميه", "العملات المشفره", "العملات الالكترونيه", "التلقيح الصناعي", "اطفال الانابيب", "زراعه الاعضاء", "نقل الاعضاء", "التبرع بالاعضاء", "نقل الدم", "الاستنساخ", "الانترنت", "الجوال", "الهاتف المحمول", "الواتس", "فيسبوك", "الفيس بوك", "الفيسبوك", "تويتر", "انستغرام", "التلفزيون", "التلفاز", "الكمبيوتر", "الحاسوب", "تحويل الجنس", "عمليات التجميل", "التسويق الشبكي", "التسويق الهرمي", "التقسيط", "الذكاء الاصطناعي", "الموت الدماغي", "موت الدماغ", "البصمه الوراثيه", "الحمض النووي", "التطعيم", "اللقاح", "كورونا", "كوفيد", "التبرع بالدم", "المصرف", "المصارف", "الايفون", "الالعاب الالكترونيه", "الهندسه الوراثيه", "الاقمار الصناعيه", "الصراف الالي", "الدفع الالكتروني", "التجاره الالكترونيه", "الشراء عبر الانترنت", "اليوتيوب", "البث المباشر", "تيك توك", "الهاتف", "الايميل", "المواقع الالكترونيه"]


class Node:
    def __init__(self, id, title, parent=0, children=None, q=None, total=0):
        self.id, self.title, self.parent = id, title, parent
        self.children = children or []
        self.q = q or []
        self.total = total


class Question:
    __slots__ = ("num", "aid", "title")

    def __init__(self, num, aid, title):
        self.num, self.aid, self.title = num, aid, title


class Index:
    def __init__(self):
        self.nodes = {}
        self.roots = []
        self.qs = []
        self.base_qs = 0
        # search structures
        self._titles = None
        self._df = None
        self._bodies = None
        self._body_cnt = -1

    def by_number(self, n):
        if n < 1 or n > len(self.qs):
            return None
        return self.qs[n - 1]

    def subtree_q(self, id):
        seen, out = set(), []

        def walk(i):
            n = self.nodes[i]
            for q in n.q:
                if q not in seen:
                    seen.add(q)
                    out.append(q)
            for c in n.children:
                walk(c)
        walk(id)
        return out

    def match_titles(self, inc, exc):
        out = []
        for q in self.qs:
            if q.aid < 0:
                continue
            t = norm_ar(q.title)
            if any(e in t for e in exc):
                continue
            if any(w in t for w in inc):
                out.append(q.num)
        return out

    def add_virtual(self):
        self.roots += [NODE_QADA, NODE_NAWAZL, NODE_CUSTOM]
        q = self.match_titles(QADA_WORDS, QADA_EXCLUDE)
        self.nodes[NODE_QADA] = Node(NODE_QADA, "القضاء (تجميع آلي من عناوين الفتاوى)", q=q, total=len(q))
        n = self.match_titles(NAWAZL_WORDS, [])
        self.nodes[NODE_NAWAZL] = Node(NODE_NAWAZL, "قضايا فقهية جديدة ونوازل معاصرة (تجميع آلي من عناوين الفتاوى)", q=n, total=len(n))
        self.nodes[NODE_CUSTOM] = Node(NODE_CUSTOM, CUSTOM_NAME)

    def rebuild_custom(self):
        if self.base_qs == 0:
            self.base_qs = len(self.qs)
        del self.qs[self.base_qs:]
        for i in [i for i in self.nodes if CAT_BASE <= i < MERGE_ID]:
            del self.nodes[i]
        root = self.nodes[NODE_CUSTOM]
        root.children, root.q = [], []
        by_cat = {}
        for c in CUSTOM["qs"]:
            num = len(self.qs) + 1
            self.qs.append(Question(num, -c["id"], c["title"]))
            by_cat.setdefault(c["cat"], []).append(num)
        for c in CUSTOM["cats"]:
            cid = CAT_BASE + c["id"]
            self.nodes[cid] = Node(cid, c["name"], parent=NODE_CUSTOM, q=by_cat.get(c["id"], []),
                                   total=len(by_cat.get(c["id"], [])))
            root.children.append(cid)
        root.q = by_cat.get(0, [])
        root.total = len(CUSTOM["qs"])
        self._titles = None
        self._bodies = None

    # ---- search
    def _build_titles(self):
        if self._titles is not None and len(self._titles) == len(self.qs):
            return
        self._titles = []
        self._df = {}
        for q in self.qs:
            m = {}
            for t in tokens(q.title):
                m[t] = m.get(t, 0) + 1
            self._titles.append(m)
            for t in m:
                self._df[t] = self._df.get(t, 0) + 1
        self._bodies = None

    def _build_bodies(self):
        cnt = stored_count() + len(self.qs)
        if self._bodies is not None and self._body_cnt == cnt:
            return
        self._bodies = {}
        self._body_cnt = cnt
        for q in self.qs:
            if q.aid < 0:
                t = custom_text(q.aid)
            elif is_stored(q.aid):
                t = load_stored(q.aid)
            else:
                t = None
            if not t:
                continue
            m = {}
            for w in tokens(t):
                m[w] = m.get(w, 0) + 1
            self._bodies[q.num] = m

    def search(self, query, scope, mode, use_bodies):
        self._build_titles()
        if use_bodies:
            self._build_bodies()
        qt = tokens(query)
        if not qt:
            return []
        n = float(len(self.qs))
        res = []
        for num in scope:
            if num < 1 or num > len(self.qs):
                continue
            title = self._titles[num - 1]
            body = self._bodies.get(num, {}) if use_bodies else {}
            score, matched = 0.0, 0
            for t in qt:
                idf = math.log(1 + n / float(1 + self._df.get(t, 0)))
                tf = title.get(t, 0) * 3 + body.get(t, 0) * 0.3
                if tf > 0:
                    matched += 1
                    score += idf * (tf * 2.2) / (tf + 1.2)
                else:
                    for k in title:
                        if (len(t) >= 3 and k.startswith(t)) or (len(k) >= 3 and t.startswith(k)):
                            matched += 1
                            score += idf * 0.8
                            break
            if matched == 0 or (mode == "all" and matched < len(qt)):
                continue
            score += matched * 2
            res.append((score, num))
        res.sort(key=lambda x: -x[0])  # stable
        return [r[1] for r in res]


# ---------------------------------------------------------------- loading indexes
def load_index():
    with open(os.path.join(APP, "index.json"), encoding="utf-8") as f:
        r = json.load(f)
    ix = Index()
    ix.roots = list(r["roots"])
    for n in r["nodes"]:
        ix.nodes[n["id"]] = Node(n["id"], n["t"], n.get("p", 0), list(n.get("c") or []), list(n.get("q") or []), n.get("n", 0))
    for i, q in enumerate(r["qs"]):
        ix.qs.append(Question(i + 1, int(q[0]), q[1]))
    ix.add_virtual()
    load_custom()
    ix.base_qs = len(ix.qs)
    ix.rebuild_custom()
    return ix


BAZ_URLS = {}


def load_baz_index():
    with gzip.open(os.path.join(APP, "bazindex.json.gz"), "rt", encoding="utf-8") as f:
        raw = f.read()
    recs = []
    for line in raw.split("\n"):
        line = line.strip()
        if not line:
            continue
        try:
            recs.append(json.loads(line))
        except Exception:
            continue
    recs.sort(key=lambda r: r["id"])
    BAZ_URLS.clear()
    ix = Index()
    num_of = {}
    for i, r in enumerate(recs):
        ix.qs.append(Question(i + 1, BAZ_OFFSET + r["id"], r["title"]))
        num_of[r["id"]] = i + 1
        BAZ_URLS[r["id"]] = r["url"]
    for k in range(1, 5):
        ix.nodes[k] = Node(k, BAZ_KIND_NAMES[k - 1])
        ix.roots.append(k)
    for r in recs:
        root = ix.nodes.get(r["kind"])
        if root is None:
            continue
        num = num_of[r["id"]]
        added = False
        for c in r.get("cats") or []:
            if c.get("type") != "objective":
                continue
            nid = r["kind"] * 100000 + c["id"]
            n = ix.nodes.get(nid)
            if n is None:
                n = Node(nid, c["name"], parent=r["kind"])
                ix.nodes[nid] = n
                root.children.append(nid)
            n.q.append(num)
            added = True
        if not added:
            nid = r["kind"] * 100000 + 99999
            n = ix.nodes.get(nid)
            if n is None:
                n = Node(nid, "بدون تصنيف", parent=r["kind"])
                ix.nodes[nid] = n
                root.children.append(nid)
            n.q.append(num)
    for k in range(1, 5):
        root = ix.nodes[k]
        root.children.sort(key=lambda c: (ix.nodes[c].title == "بدون تصنيف", ix.nodes[c].title))
        for cid in root.children:
            n = ix.nodes[cid]
            n.total = len(n.q)
            root.total += len(n.q)
    return ix


def merge_indexes(a, bz):
    m = Index()
    m.nodes = dict(a.nodes)
    base = len(a.qs)
    m.qs = list(a.qs) + [Question(base + i + 1, q.aid, q.title) for i, q in enumerate(bz.qs)]
    for nid, n in bz.nodes.items():
        m.nodes[nid + MERGE_ID] = Node(nid + MERGE_ID, n.title, n.parent + MERGE_ID,
                                       [c + MERGE_ID for c in n.children], [q + base for q in n.q], n.total)
    w1 = Node(-1, SITE_NAME)
    w2 = Node(-2, "فتاوى ابن باز")
    for r in a.roots:
        w1.children.append(r)
        w1.total += a.nodes[r].total
    for r in bz.roots:
        w2.children.append(r + MERGE_ID)
        w2.total += bz.nodes[r].total
    m.nodes[-1], m.nodes[-2] = w1, w2
    m.roots = [-1, -2]
    m.base_qs = a.base_qs  # custom questions live in the Islamqa part
    return m


# ---------------------------------------------------------------- config, favorites, history, notes
def load_config():
    c = load_json(os.path.join(DATA, "config.json"), {})
    return {"offline": bool(c.get("offline", False)), "font": int(c.get("font", 0) or 0)}


def save_config(c):
    save_json(os.path.join(DATA, "config.json"), c)


class Favs:
    def __init__(self):
        self.list = load_json(os.path.join(DATA, "favorites.json"), [])

    def save(self):
        save_json(os.path.join(DATA, "favorites.json"), self.list)

    def has(self, aid):
        return any(x.get("a") == aid for x in self.list)

    def toggle(self, q):
        for i, x in enumerate(self.list):
            if x.get("a") == q.aid:
                del self.list[i]
                self.save()
                return False
        self.list.append({"n": q.num, "a": q.aid, "t": q.title})
        self.save()
        return True


class Hist:
    def __init__(self):
        d = load_json(os.path.join(DATA, "history.json"), {})
        self.aids = list(d.get("a") or []) if isinstance(d, dict) else []

    def add(self, q):
        na = [q.aid] + [a for a in self.aids if a != q.aid]
        self.aids = na[:200]
        save_json(os.path.join(DATA, "history.json"), {"a": self.aids})

    def nums(self, ix):
        by = {q.aid: q.num for q in ix.qs}
        return [by[a] for a in self.aids if a in by]


def get_note(aid):
    return load_json(os.path.join(DATA, "notes.json"), {}).get(str(aid), "")


def save_note(aid, text):
    m = load_json(os.path.join(DATA, "notes.json"), {})
    if not text.strip():
        m.pop(str(aid), None)
    else:
        m[str(aid)] = text
    save_json(os.path.join(DATA, "notes.json"), m)


# ---------------------------------------------------------------- stored (offline) fatwas
_stored = None
_stored_lock = threading.Lock()


def _store_path(aid):
    return os.path.join(STORE, "%d.gz" % aid)


def _load_stored_set():
    global _stored
    s = set()
    try:
        for n in os.listdir(STORE):
            if n.endswith(".gz") and n[:-3].isdigit():
                s.add(int(n[:-3]))
    except Exception:
        pass
    _stored = s


def is_stored(aid):
    if aid < 0:
        return True
    with _stored_lock:
        if _stored is None:
            _load_stored_set()
        return aid in _stored


def stored_count():
    is_stored(0)
    with _stored_lock:
        return len(_stored)


def load_stored(aid):
    if aid < 0:
        return custom_text(aid)
    try:
        with gzip.open(_store_path(aid), "rt", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return None


def save_stored(aid, text):
    tmp = _store_path(aid) + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, _store_path(aid))
    with _stored_lock:
        if _stored is None:
            _load_stored_set()
        _stored.add(aid)


def delete_stored(aid):
    try:
        os.remove(_store_path(aid))
    except Exception:
        pass
    with _stored_lock:
        if _stored is not None:
            _stored.discard(aid)


# ---------------------------------------------------------------- custom questions
CUSTOM = {"cats": [], "qs": [], "next": 1}
_custom_lock = threading.Lock()


def load_custom():
    d = load_json(os.path.join(DATA, "custom.json"), {})
    CUSTOM["cats"] = list(d.get("cats") or [])
    CUSTOM["qs"] = list(d.get("qs") or [])
    CUSTOM["next"] = max(1, int(d.get("next") or 1))


def save_custom():
    save_json(os.path.join(DATA, "custom.json"), CUSTOM)


def custom_text(aid):
    for c in CUSTOM["qs"]:
        if -c["id"] == aid:
            s = "سؤال من اختياري: %s\n\n" % c["title"]
            if c.get("q", "").strip():
                s += "نص السؤال: " + c["q"] + "\n\n"
            s += "الجواب:\n" + c["a"] + "\n\nالمصدر: كتبته أنت بنفسك (محفوظ على جهازك فقط)"
            return s
    return None


def find_custom(cid):
    for c in CUSTOM["qs"]:
        if c["id"] == cid:
            return c
    return None


def delete_custom(cid):
    CUSTOM["qs"] = [c for c in CUSTOM["qs"] if c["id"] != cid]
    save_custom()


def add_or_edit_custom(cq):
    """cq has id 0 for a new one. Returns the saved dict."""
    with _custom_lock:
        if not cq.get("id"):
            cq["id"] = CUSTOM["next"]
            CUSTOM["next"] += 1
            CUSTOM["qs"].append(cq)
        else:
            for i, c in enumerate(CUSTOM["qs"]):
                if c["id"] == cq["id"]:
                    CUSTOM["qs"][i] = cq
    save_custom()
    return cq


def add_cat(name):
    with _custom_lock:
        CUSTOM["cats"].append({"id": CUSTOM["next"], "name": name})
        CUSTOM["next"] += 1
    save_custom()


def rename_cat(cid, name):
    for c in CUSTOM["cats"]:
        if c["id"] == cid:
            c["name"] = name
    save_custom()


def delete_cat(cid):
    CUSTOM["cats"] = [c for c in CUSTOM["cats"] if c["id"] != cid]
    for q in CUSTOM["qs"]:
        if q["cat"] == cid:
            q["cat"] = 0
    save_custom()


# ---------------------------------------------------------------- fetching and parsing
def is_baz(aid):
    return aid >= BAZ_OFFSET


def answer_url(aid):
    if is_baz(aid):
        return BAZ_URLS.get(aid - BAZ_OFFSET, "")
    return "https://islamqa.info/ar/answers/%d" % aid


_RE_TAG = re.compile(r"<[^>]*>", re.S)
_RE_BLOCK = re.compile(r"</p>|<br\s*/?>|</li>|</div>|</h[1-6]>|</section>", re.I)
_RE_SPACES = re.compile(r"[ \t\u00a0]+")
_RE_BLANK = re.compile(r"\n{3,}")
_RE_QTITLE = re.compile(r'data-sut="question-title"[^>]*>(.*?)</h1>', re.S)
_RE_QNUM = re.compile(r'data-sut="question-number"[^>]*>.*?</h2><div[^>]*>(.*?)</div></section>', re.S)
_RE_SOURCE = re.compile(r'data-sut="fatwa-source"[^>]*>(.*?)</p>', re.S)
_RE_DATE = re.compile(r'data-sut="publication-date".*?</svg>(.*?)</time>', re.S)
_RE_ANS_START = re.compile(r'data-sut="answer-text"[^>]*>')
_RE_BAZ_Q = re.compile(r"article-title__question.*?<div[^>]*>(.*?)</div>", re.S)
_RE_BAZ_ANS = re.compile(r'class="article-content">(.*?)</article>', re.S)


def clean(s):
    s = _RE_BLOCK.sub("\n", s)
    s = _RE_TAG.sub("", s)
    s = html.unescape(s)
    s = s.replace("\r", "")
    lines = [_RE_SPACES.sub(" ", l).strip() for l in s.split("\n")]
    s = "\n".join(lines)
    s = _RE_BLANK.sub("\n\n", s)
    return s.strip()


def inner_div(h, pos):
    depth, i = 1, pos
    while i < len(h):
        o = h.find("<div", i)
        c = h.find("</div>", i)
        if c < 0:
            return h[pos:]
        if 0 <= o < c:
            depth += 1
            i = o + 4
            continue
        depth -= 1
        if depth == 0:
            return h[pos:c]
        i = c + 6
    return h[pos:]


def _http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read(8 << 20).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise RuntimeError("الموقع رد برقم %d" % e.code)


def parse_answer(h, q):
    title = q.title
    m = _RE_QTITLE.search(h)
    if m:
        title = clean(m.group(1))
    loc = _RE_ANS_START.search(h)
    if not loc:
        raise RuntimeError("ما قدرتش أقرا نص الجواب من الصفحة (شكل الموقع ممكن يكون اتغير)")
    ans = clean(inner_div(h, loc.end()))
    if not ans:
        raise RuntimeError("نص الجواب فاضي")
    sb = ["السؤال رقم %d: %s\n\n" % (q.num, title)]
    m = _RE_QNUM.search(h)
    if m:
        qt = clean(m.group(1))
        if qt and qt != title:
            sb.append("نص السؤال: %s\n\n" % qt)
    sb.append("الجواب:\n%s\n\n" % ans)
    src = SITE_NAME
    m = _RE_SOURCE.search(h)
    if m and clean(m.group(1)):
        src = clean(m.group(1))
    sb.append("المصدر: %s (موقع الإسلام سؤال وجواب)\n" % src)
    m = _RE_DATE.search(h)
    if m and clean(m.group(1)):
        sb.append("التاريخ: %s\n" % clean(m.group(1)))
    sb.append("الرابط: %s\n" % answer_url(q.aid))
    return "".join(sb)


def fetch_baz_answer(q):
    url = BAZ_URLS.get(q.aid - BAZ_OFFSET, "")
    if not url:
        raise RuntimeError("رقم غير معروف")
    h = _http_get(url)
    sb = ["السؤال:\n"]
    m = _RE_BAZ_Q.search(h)
    sb.append(clean(m.group(1)) if m else q.title)
    sb.append("\n\nالجواب:\n")
    m = _RE_BAZ_ANS.search(h)
    if not m:
        raise RuntimeError("مش قادر أطلع نص الجواب من الصفحة")
    ans = clean(m.group(1))
    if ans.startswith("الجواب:"):
        ans = ans[len("الجواب:"):]
    sb.append(ans.strip())
    sb.append("\n\nالمصدر: " + url + "\n" + BAZ_NOTICE)
    return "".join(sb)


def fetch_answer(q):
    if is_baz(q.aid):
        return fetch_baz_answer(q)
    return parse_answer(_http_get(answer_url(q.aid)), q)


# ---------------------------------------------------------------- download for offline
def size_text(n):
    mb = n * AVG_STORED_BYTES / 1e6
    return "أقل من 1 ميجا" if mb < 1 else "حوالي %.0f ميجا" % mb


def download(ix, nums, stop, progress, fetch=None, delay=0.45):
    """3 slow workers, stops at once on 403/429. progress(res dict) is called after each fatwa."""
    fetch = fetch or fetch_answer
    todo, skipped = [], 0
    for n in nums:
        q = ix.by_number(n)
        if q is None:
            continue
        if is_stored(q.aid):
            skipped += 1
        else:
            todo.append(n)
    res = {"done": 0, "failed": 0, "skipped": skipped, "total": len(todo), "aborted": "", "stopped": False}
    lock = threading.Lock()
    abort = threading.Event()
    it = iter(todo)

    def report(f):
        with lock:
            f()
            r = dict(res)
        if progress:
            progress(r)

    def worker():
        while True:
            if stop.is_set() or abort.is_set():
                return
            with lock:
                n = next(it, None)
            if n is None:
                return
            q = ix.by_number(n)
            err, txt = None, None
            for _try in range(2):
                try:
                    txt = fetch(q)
                    err = None
                    break
                except Exception as e:
                    err = e
                    s = str(e)
                    if "429" in s or "403" in s:
                        abort.set()
                        report(lambda s=s: res.__setitem__("aborted", s))
                        return
                    time.sleep(2)
            if err is None:
                try:
                    save_stored(q.aid, txt)
                except Exception as e:
                    err = e
            if err is not None:
                report(lambda: res.__setitem__("failed", res["failed"] + 1))
            else:
                report(lambda: res.__setitem__("done", res["done"] + 1))
            time.sleep(delay)

    ths = [threading.Thread(target=worker, daemon=True) for _ in range(3)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    res["stopped"] = stop.is_set()
    return res


# ---------------------------------------------------------------- misc
def daily_fatwa(cands, day_ts):
    if not cands:
        return 0
    d = int(day_ts // 86400)
    return cands[(d * 7919) % len(cands)]


def export_dir():
    d = os.path.join(HOME, "Documents", "موسوعة الفتاوى - تصدير")
    os.makedirs(d, exist_ok=True)
    return d


def export_text(name, text):
    p = os.path.join(export_dir(), name)
    with open(p, "w", encoding="utf-8-sig") as f:
        f.write(text)
    return p
