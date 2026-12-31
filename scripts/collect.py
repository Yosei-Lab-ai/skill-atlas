#!/usr/bin/env python3
"""Collect facts about installed skills and their recorded use into collected.json. See README.md.

Read-only on agent data, no network, standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import time
import tempfile
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapters import agy, claude, codex  # noqa: E402
from adapters import common as C  # noqa: E402

ADAPTERS = {"claude": claude, "codex": codex, "agy": agy}
ASSETS = Path(__file__).resolve().parent.parent / "assets"
MAKERS = {"claude": "Anthropic", "codex": "OpenAI", "agy": "Google"}
BY = ("user", "agent", "system", "unknown")


# ---------------------------------------------------------------- cache
def code_version(ad) -> str:
    """Changes when the reader or the time zone changes, so that old extracts are not reused."""
    m = hashlib.sha256()
    for f in (C.__file__, ad.__file__):
        m.update(Path(f).read_bytes())
    m.update(repr((time.tzname, time.timezone)).encode())
    return m.hexdigest()[:16]


def write_atomic(path: Path, text: str):
    fh = tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8",
                                     newline="\n", delete=False)
    try:
        with fh:
            fh.write(text)
        os.replace(fh.name, path)
    finally:
        Path(fh.name).unlink(missing_ok=True)


class Cache:
    """Per file: size and time -> what was extracted. Keys are one-way, so no path or id is stored."""

    def __init__(self, path: Path):
        self.path = path
        old = C.read_json(path, {}) or {}
        self.old = old.get("files", {}) if isinstance(old, dict) and old.get("version") == 2 else {}
        if not isinstance(self.old, dict):
            self.old = {}
        self.hits = 0
        self.new = {}
        self.saved = time.monotonic()

    def get(self, key, sig):
        v = self.old.get(key)
        if (isinstance(v, list) and len(v) == 2 and v[0] == sig
                and isinstance(v[1], dict) and isinstance(v[1].get("u"), list)):
            self.hits += 1
            self.new[key] = v
            return v[1]
        return None

    def put(self, key, sig, value):
        self.new[key] = [sig, value]
        if time.monotonic() - self.saved > 60:  # an interrupted first run can continue
            self.save({**self.old, **self.new})

    def save(self, files=None):
        write_atomic(self.path, json.dumps({"version": 2, "files": files or self.new},
                                           ensure_ascii=False, separators=(",", ":")))
        self.saved = time.monotonic()


# ---------------------------------------------------------------- reading
def read_agent(ad, home: Path, cache: Cache, zstd: C.Zstd, log):
    files, bad = ad.sources(home)
    bad, extra = Counter(bad), sum(bad.values())
    parsed, done, version = [], 0, code_version(ad)
    t0 = time.monotonic()
    last = t0
    log(f"  {ad.ID}: {len(files)} readable candidates / 読み取り対象")
    for index, (path, how) in enumerate(files):
        if (index and index % 500 == 0) or time.monotonic() - last >= 3:
            last = time.monotonic()
            log(f"  {ad.ID}: {index}/{len(files)} files / 処理済み · {last - t0:.1f} s")
        key = C.h(ad.ID, version, how, path)
        try:
            sig = C.file_sig(path)
        except OSError:
            bad["open_failed"] += 1
            continue
        got = cache.get(key, sig)
        if got is None:
            fh = None
            try:
                fh = zstd.open(path) if how == "zst" else open(path, "rb")
                got = ad.parse(fh, path, how)
            except C.ZstdMissing:
                bad["zstd_missing"] += 1
                continue
            except Exception as e:  # damaged file; the libraries raise different types
                bad["open_failed"] += 1
                if bad["open_failed"] == 1:  # the total is in the coverage
                    log("  %s: a history file could not be read: %s" % (ad.ID, type(e).__name__))
                continue
            finally:
                if fh is not None:
                    fh.close()
            cache.put(key, sig, got)
        parsed.append(got)
        done += 1
    log(f"  {ad.ID}: {done}/{len(files) + extra} read / 読取成功 · {sum(bad.values())} skipped / 欠測")
    return parsed, len(files) + extra, done, bad


def merge_uses(parsed):
    """Copies of one record count once; then one skill counts once per turn."""
    uses = [dict(u) for p in parsed for u in p["u"]]
    uses.sort(key=lambda u: u["t"])
    first = {}
    hist = []
    for u in uses:
        if u.get("h"):
            hist.append(u)
            continue
        v = first.get(u["i"])
        if v is None:
            first[u["i"]] = u
        elif v["a"] is None:
            v["a"] = u["a"]
    uses = list(first.values())
    # the prompt history repeats commands that transcripts also hold
    slash = defaultdict(list)
    for u in uses:
        if u.get("s"):
            slash[u["n"].lower()].append(u["t"])
    for u in {(x["n"], x["t"]): x for x in hist}.values():
        near = [t for t in slash[u["n"].lower()] if abs(t - u["t"]) <= 120]
        if near:
            slash[u["n"].lower()].remove(near[0])
        else:
            uses.append(u)
    uses.sort(key=lambda u: u["t"])
    return uses


# ---------------------------------------------------------------- skills on disk
def catalogue(ad, home: Path, listing):
    """Unique entries, and a lookup from every known spelling to an entry."""
    order = {"user": 0, "builtin": 1, "plugin": 2, "project": 3}
    raw = [e for e in ad.installed(home, ASSETS) if e]
    raw.sort(key=lambda e: (e["name"].startswith("/"), order.get(e["place"], 9), e["status"] != "installed",
                            e["kind"] == "command", e["name"], e["plugin"] or ""))
    entries, by_id, look = [], {}, {}
    for e in raw:
        e["id"] = "%s:%s" % (ad.ID, e["name"])
        old = by_id.get(e["id"])
        if old:
            same = old["hash"] == e["hash"] or (old["plugin"] == e["plugin"] and e["plugin"]) or \
                e["place"] == "project" or not e["plugin"]
            if not same:
                e["id"] = "%s:%s:%s" % (ad.ID, e["plugin"], e["name"])
                same = e["id"] in by_id
                old = by_id.get(e["id"])
            if same:
                look.setdefault(((e["plugin"] or "").lower(), e["name"].lower()), old)
                continue
        by_id[e["id"]] = e
        entries.append(e)
        look.setdefault(((e["plugin"] or "").lower(), e["name"].lower()), e)
    if ad.ID == "claude" and listing:
        for full, (_, _, text) in listing.items():
            plug, _, bare = full.rpartition(":")
            if (plug.lower(), bare.lower()) in look:
                continue
            # offered to the model, but no file on disk: it ships inside the program
            e = claude.builtin(bare, text.rstrip("…").rstrip(), "skill")
            e.update(plugin=plug or None, id="claude:" + bare, place="unknown" if plug and plug != "anthropic-skills" else "builtin")
            if e["id"] in by_id:
                if not plug:
                    continue
                e["id"] = "claude:" + full
            by_id[e["id"]] = e
            entries.append(e)
            look[(plug.lower(), bare.lower())] = e
    alone = defaultdict(list)
    for (plug, bare), e in look.items():
        if e not in alone[bare]:
            alone[bare].append(e)
    for e in entries:
        if e["alias"] and e["alias"].lower() != e["name"].lower():
            look.setdefault(((e["plugin"] or "").lower(), e["alias"].lower()), e)
    return entries, look, alone


def resolve(ad, u, look, alone, by_id):
    """The entry a use belongs to; None when it cannot be told to be a skill."""
    name, plug = u["n"], (u["p"] or "")
    if ad.ID == "claude" and ":" in name:
        plug, _, name = name.rpartition(":")
    low = name.lower()
    e = look.get((plug.lower(), low))
    if e:
        return e
    if not plug and len(alone.get(low, [])) == 1:
        return alone[low][0]
    if ad.ID == "claude" and not plug:
        e = look.get(("", "/" + low))
        if e:
            return e
    if u.get("s") or u.get("m"):  # a typed word or a loose path that matches nothing known
        return None
    key = "%s:%s" % (ad.ID, name)
    if key in by_id and by_id[key]["status"] != "gone" and plug:
        key = "%s:%s:%s" % (ad.ID, plug, name)
    if key not in by_id:
        by_id[key] = {"id": key, "name": name, "alias": None, "plugin": plug or None, "kind": "skill",
                      "place": "plugin" if plug else "unknown", "status": "gone", "file": None, "fm": {}, "meta": {},
                      "version": None, "updated": None, "hash": None, "description": ""}
    return by_id[key]


# ---------------------------------------------------------------- origin
_REMOTE = re.compile(r"(?:https?://|git@|ssh://)(?:[^@/\s]*@)?[^/:\s]+[/:](?:\d+/)?([\w.\-]+)/([\w.\-]+?)(?:\.git)?/?$")
_COPYRIGHT = re.compile(r"(?im)^\W*copyright\s*(?:\(c\)|©)?\s*(?:\d{4}[\d,\s\-–]*(?:present)?)?\s*(?:by\s+)?([^\[\]\n{}]{2,80})$")


def git_owner(folder: Path):
    """Owner of the origin remote of the repository that holds a folder."""
    for d in [folder, *folder.parents]:
        g = d / ".git"
        try:
            if g.is_file():
                m = re.match(r"gitdir:\s*(.+)", C.read_text(g).strip())
                g = (d / m.group(1)) if m else g
                common = g / "commondir"
                if common.is_file():
                    g = g / C.read_text(common).strip()
            if (g / "config").is_file():
                sec = ""
                for ln in C.read_text(g / "config").splitlines():
                    ln = ln.strip()
                    if ln.startswith("["):
                        sec = ln
                    elif sec == '[remote "origin"]' and ln.startswith("url"):
                        m = _REMOTE.search(ln.split("=", 1)[-1].strip())
                        return m.group(1) if m else None
                return None
        except OSError:
            return None
    return None


class Origins:
    def __init__(self, ad, home: Path, config: dict):
        self.ad = ad
        self.home = Path(os.path.realpath(home))
        self.config = config.get("origin") or {}
        self.own = {str(a).strip().lower() for a in config.get("own_authors") or []}
        self.me = {home.name.lower()}
        try:
            sec = ""
            for ln in C.read_text(home / ".gitconfig").splitlines():
                ln = ln.strip().lower()
                if ln.startswith("["):
                    sec = ln
                m = re.match(r"(name|email)\s*=\s*(.+)", ln)
                if m and sec == "[user]":
                    v = m.group(2).strip().strip('"')
                    self.me |= {v, v.split("@")[0]}
        except OSError:
            pass
        self.memo = {}
        self.by_hash = {}

    def _is_maker(self, who):
        return who.strip().lower() in self.ad.MAKER

    def _judge(self, who, reason):
        """(origin, reason, maker) for a named author; None when the name proves nothing."""
        if not who or not isinstance(who, str):
            return None
        who = re.sub(r"\s*[<(][^>)]*[@/][^>)]*[>)]", "", who).strip().strip("\"'")[:80]
        low = who.lower()
        if not who or "@" in who:
            return None
        if low in self.own:
            return "own", "own_author", None
        if low in self.me:
            return None  # looks like this PC's user, but only the config may say "own"
        if self._is_maker(who):
            return "official", "maker_of_agent", MAKERS[self.ad.ID]
        return "other", reason, who

    def _remote(self, folder: Path):
        k = str(folder)
        if k not in self.memo:
            self.memo[k] = git_owner(folder)
        return self.memo[k]

    def learn(self, folder: Path):
        """Skills are often copied out of a cloned collection; the clone still names its source."""
        for d in C.subdirs(folder):
            if not (d / ".git").exists():
                continue
            owner = self._remote(d)
            if owner:
                for s in C.subdirs(d):
                    e = C.skill_entry(s / "SKILL.md", s.name, "user")
                    if e:
                        self.by_hash[e["hash"]] = owner

    def of(self, e):
        v = self.config.get(e["id"])
        if v in ("own", "official", "other", "unknown"):
            return v, "config", None
        if e["place"] == "builtin":
            return "official", "builtin", MAKERS[self.ad.ID]
        fm, meta = e["fm"], e["meta"]
        for a in (fm.get("author"), meta.get("author"), meta.get("publisher"), fm.get("publisher")):
            r = self._judge(a, "author")
            if r:
                return r
        up = meta.get("upstream-repo") or meta.get("repository") or fm.get("repository") or fm.get("upstream")
        if isinstance(up, str) and up:
            m = _REMOTE.search(up) or re.match(r"([\w.\-]+)/[\w.\-]+$", up)
            r = self._judge(m.group(1), "git_remote") if m else None
            if r:
                return r
        if e["place"] == "plugin" and e["file"]:
            r = self._judge(e.get("author"), "plugin_marketplace")
            if r:
                return r
            mk = e.get("market") or ""
            m = _REMOTE.search(mk) or re.match(r"([\w.\-]+)/[\w.\-]+$", mk)
            r = self._judge(m.group(1), "plugin_marketplace") if m else None
            if r:
                return r
            if self.ad.ID == "agy" and re.match(r"antigravity-[\w\-]*official$", mk):
                return "official", "maker_of_agent", "Google"
            return "unknown", "no_evidence", None
        if e["plugin"] == "anthropic-skills" and e["file"]:
            if str((e.get("synced") or {}).get("source") or "").startswith("anthropic"):
                return "official", "maker_of_agent", "Anthropic"
        if not e["file"]:
            return "unknown", "no_evidence", None
        folder = Path(os.path.realpath(e["file"])).parent
        if e["place"] != "project":
            # stop at the home folder: a repository of dotfiles says nothing about the skill
            owner = self._remote(folder) if not self._dotfiles(folder) else None
            r = self._judge(owner or self.by_hash.get(e["hash"]), "git_remote")
            if r:
                return r
        for n in ("LICENSE", "LICENSE.txt", "LICENSE.md", "LICENCE"):
            try:
                m = _COPYRIGHT.search(C.read_text(folder / n)[:4000])
            except OSError:
                continue
            r = self._judge(re.sub(r"[.,]?\s*all rights reserved.*$", "", m.group(1), flags=re.I).strip(" ."),
                            "licence") if m else None
            if r:
                return r
        if self.ad.ID == "agy" and e["place"] == "user":
            return "own", "user_install_inferred", None
        return "unknown", "no_evidence", None

    def _dotfiles(self, folder: Path) -> bool:
        for d in [folder, *folder.parents]:
            if (d / ".git").exists():
                return d == self.home or d.parent == self.home and d.name.startswith(".")
        return False


# ---------------------------------------------------------------- texts
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uac00-\ud7af々ー]+")
_WORD = re.compile(r"[a-z][a-z0-9+#]{1,}")
_STOP = set("the a an and or of to in on for with is are be this that it as by from at use when user asks you your "
            "skill skills can not do if into any all".split())


def terms(text: str) -> Counter:
    text = text.lower()
    c = Counter(w for w in _WORD.findall(text) if w not in _STOP)
    for run in _CJK.findall(text):
        c.update(run[i:i + 2] for i in range(len(run) - 1))
    return c


def similar(skills):
    docs = {s["id"]: terms(s["description"]) for s in skills if s["description"] and s["status"] != "gone"}
    df = Counter(t for d in docs.values() for t in d)
    n = len(docs)
    vec = {}
    for k, d in docs.items():
        v = {t: (1 + math.log(f)) * math.log((1 + n) / (1 + df[t])) for t, f in d.items()}
        norm = math.sqrt(sum(x * x for x in v.values()))
        if norm:
            vec[k] = {t: x / norm for t, x in v.items()}
    index = defaultdict(list)
    for k, v in vec.items():
        for t, x in v.items():
            index[t].append((k, x))
    for s in skills:
        score = defaultdict(float)
        for t, x in vec.get(s["id"], {}).items():
            for k, y in index[t]:
                score[k] += x * y
        score.pop(s["id"], None)
        top = sorted(((round(v, 2), k) for k, v in score.items() if round(v, 2) >= 0.3), key=lambda p: (-p[0], p[1]))
        s["similar"] = [{"id": k, "score": min(v, 1.0)} for v, k in top[:3]]


# ---------------------------------------------------------------- one agent
def months_between(a: str, b: str):
    y, m = int(a[:4]), int(a[5:7])
    out = []
    while "%04d-%02d" % (y, m) <= b[:7]:
        out.append("%04d-%02d" % (y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def tally(us):
    def after(xs):
        ch = [x for x in xs if x["a"] is not None]
        return {"checked": len(ch), "correction_signal": sum(x["a"] for x in ch)}

    def by(xs):
        c = Counter(x["b"] for x in xs)
        return {k: c[k] for k in BY}
    per = defaultdict(list)
    for u in us:
        per[C.local_day(u["t"])[:7]].append(u)
    per = dict(sorted(per.items()))
    return {"total": len(us), "months": {m: len(x) for m, x in per.items()}, "by": by(us),
            "by_months": {m: by(x) for m, x in per.items()},
            "first": C.local_iso(min((u["t"] for u in us), default=None)),
            "last": C.local_iso(max((u["t"] for u in us), default=None)),
            "after": after(us), "after_months": {m: after(x) for m, x in per.items()}}


def extra_uses(path, agent):
    """One JSON object per line: {"agent","name","ts"} and optionally "by" and "plugin"."""
    out = []
    if not path:
        return out
    for n, ln in enumerate(C.read_text(path).splitlines()):
        try:
            o = json.loads(ln)
        except ValueError:
            continue
        ts = C.parse_ts(o.get("ts")) if isinstance(o, dict) else None
        if ts is None or o.get("agent") != agent or not o.get("name"):
            continue
        k = C.h("extra", agent, o["name"], ts)
        out.append({"n": str(o["name"]), "p": o.get("plugin"), "t": ts, "i": k, "k": k, "c": k,
                    "b": o.get("by") if o.get("by") in BY else "unknown", "a": None, "x": 1})
    return out


def collect_agent(ad, home, args, config, cache, zstd, log):
    is_found = ad.found(home)
    parsed, seen, done, bad = read_agent(ad, home, cache, zstd, log) if is_found else ([], 0, 0, Counter())
    listing = None
    for p in parsed:
        if p.get("l") and (listing is None or p["l"]["t"] > listing["t"]):
            listing = p["l"]
    shown = listing["e"] if listing else {}
    # Shared skill directories can exist before the first agent session.
    entries, look, alone = catalogue(ad, home, shown)
    is_found = is_found or bool(entries)
    by_id = {e["id"]: e for e in entries}

    in_period = lambda d: args.start <= d <= args.to  # noqa: E731
    per, talks, turns = defaultdict(list), defaultdict(set), {}
    for u in merge_uses(parsed) + extra_uses(args.extra_uses, ad.ID):
        e = resolve(ad, u, look, alone, by_id)
        if e is None:
            continue
        if u.get("x") and any(abs(v["t"] - u["t"]) <= 60 for v in per[e["id"]]):
            continue
        key = (u["k"], e["id"])
        if key in turns:
            if turns[key]["a"] is None:
                turns[key]["a"] = u["a"]
            continue
        turns[key] = u
        per[e["id"]].append(u)
    for k in list(per):
        per[k] = [u for u in per[k] if in_period(C.local_day(u["t"]))]
        for u in per[k]:
            talks[u["c"]].add(k)

    days = {}
    for p in parsed:
        for d, (lo, hi) in p["d"].items():
            if in_period(d):
                v = days.setdefault(d, [lo, hi])
                v[0], v[1] = min(v[0], lo), max(v[1], hi)
    active = {d[:7] for d in days}
    used = {C.local_day(u["t"])[:7] for us in per.values() for u in us}
    agent = {"id": ad.ID, "name": ad.NAME, "found": is_found, "unit": ad.UNIT,
             "coverage": {"files_seen": seen, "files_read": done,
                          "unreadable": [{"reason": r, "count": n} for r, n in sorted(bad.items())],
                          "first": C.local_iso(min((v[0] for v in days.values()), default=None)),
                          "last": C.local_iso(max((v[1] for v in days.values()), default=None))},
             "months": {m: "used" if m in used else "history" if m in active else "none"
                        for m in months_between(args.start, args.to)}}

    origins = Origins(ad, home, config)
    origins.learn(ad.base(home) / "skills")
    if ad.ID == "agy":
        for folder in ("config/skills", "antigravity/skills"):
            origins.learn(ad.base(home) / folder)
    pairs = defaultdict(Counter)
    for ks in talks.values():
        for a in ks:
            for b in ks:
                if a != b:
                    pairs[a][b] += 1
    out = []
    for e in by_id.values():
        us = per.get(e["id"], [])
        if e["status"] == "gone" and not us:
            continue
        org, why, maker = origins.of(e)
        built = e["name"].startswith("/")
        full = "%s:%s" % (e["plugin"], e["name"]) if e["plugin"] else e["name"]
        lst = None
        if ad.ID == "claude" and shown and not built and e["status"] != "gone":
            if full in shown:
                lst = {"state": "cut" if shown[full][0] else "full", "shown_chars": shown[full][1]}
            elif e["place"] != "project":  # a project skill is only offered inside its project
                lst = {"state": "absent", "shown_chars": 0}
        out.append({
            "id": e["id"], "agent": ad.ID, "name": e["name"], "plugin": e["plugin"], "kind": e["kind"],
            "place": e["place"], "status": e["status"], "origin": org, "origin_reason": why, "maker": maker,
            "version": e["version"], "updated": e["updated"], "hash": e["hash"],
            "description": C.clean(e["description"]), "invoke": ad.invoke(e),
            "uses": None if built and not us else tally(us),
            "with": [{"name": by_id[k]["name"], "count": n} for k, n in
                     sorted(pairs[e["id"]].items(), key=lambda p: (-p[1], p[0])) if n >= 2][:3],
            "listing": lst, "same_name": [], "similar": []})
    out.sort(key=lambda s: (-(s["uses"] or {}).get("total", 0), s["name"].startswith("/"), s["id"]))
    similar(out)
    return agent, out


def main(argv=None, *, cache_dir=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--home", type=Path, default=Path.home())
    ap.add_argument("--from", dest="start", default="2026-01-01")
    ap.add_argument("--to", default=date.today().isoformat())
    ap.add_argument("--config", type=Path)
    ap.add_argument("--extra-uses", type=Path)
    ap.add_argument("--agents", default="claude,codex,agy")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)
    for v in (args.start, args.to):
        try:
            date.fromisoformat(v)
        except ValueError:
            ap.error("dates must look like 2026-01-31")
    ids = [a.strip() for a in args.agents.split(",") if a.strip()]
    ids = list(dict.fromkeys(ids))
    if not ids or any(a not in ADAPTERS for a in ids):
        ap.error("--agents takes claude, codex, agy")
    config = {}
    if args.config:
        config = C.read_json(args.config)
        if not isinstance(config, dict):
            ap.error("the config file could not be read as JSON")

    def log(msg):
        if not args.quiet:
            print(msg, file=sys.stderr, flush=True)
    args.out.mkdir(parents=True, exist_ok=True)
    if cache_dir is not None:
        cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    shared = Cache(args.out / "cache.json") if cache_dir is None else None
    zstd = C.Zstd()
    agents, skills = [], []
    try:
        for a in ids:
            t0 = time.monotonic()
            log(f"{a}: scanning history / 履歴を調べています")
            cache = shared or Cache(cache_dir / (a + ".json"))
            before = cache.hits
            ag, sk = collect_agent(ADAPTERS[a], args.home, args, config, cache, zstd, log)
            if shared is None and (cache.hits != len(cache.new) or len(cache.old) != len(cache.new)):
                cache.save()
            log(f"  {a}: {cache.hits - before} cached files / キャッシュ再利用")
            agents.append(ag)
            skills += sk
            log("%s: %d uses, %d entries, %.1f s" % (a, sum((s["uses"] or {}).get("total", 0) for s in sk), len(sk),
                                                    time.monotonic() - t0))
    finally:
        zstd.close()
    names = defaultdict(list)
    for s in skills:
        if s["kind"] == "skill":
            names[s["name"].lower()].append(s)
    for group in names.values():
        for s in group:
            other = {}
            for x in group:
                if x["agent"] != s["agent"]:
                    same = bool(s["hash"]) and s["hash"] == x["hash"]
                    other[x["agent"]] = other.get(x["agent"], False) or same
            s["same_name"] = [{"agent": k, "same_text": v} for k, v in other.items()]
    if shared is not None:
        if set(ids) != set(ADAPTERS):
            shared.new = {**shared.old, **shared.new}
        shared.save()
    write_atomic(args.out / "collected.json", json.dumps(
        {"schema": 1, "generated_at": C.local_iso(time.time()), "period": {"from": args.start, "to": args.to},
         "agents": agents, "skills": skills}, ensure_ascii=False, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
