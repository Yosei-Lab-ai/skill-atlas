"""Claude Code: ~/.claude. A use is an invocation that the transcript records."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .common import (Talk, author_name, clean, h, marked_lines, newest_version, parse_ts, read_json,
                     skill_entry, skills_in, subdirs)

ID, NAME, UNIT = "claude", "Claude Code", "call"
MAKER = ("anthropic", "anthropics")
MARKERS = (b'"type":"user"', b'"type": "user"', b'"Skill"', b"<command-name>", b'"skill_listing"',
           b'"queued_command"', b'"hook_additional_context"', b'"hook_blocking_error"')
SKIP = (b'{"type":"api-request', b'{"type":"call-started', b'{"type":"queue-operation', b'{"type":"last-prompt')
_STAMP = re.compile(rb'"timestamp":\s*"([^"]{16,35})"')
_CMD = re.compile(r"<command-name>\s*/?([^<\s]+)\s*</command-name>")
_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.S)
_REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
_MACHINE = ("<system-reminder", "<task-notification", "<local-command", "<bash-", "Caveat:", "Stop hook feedback",
            "[Request interrupted", "[SYSTEM NOTIFICATION", "Base directory for this skill", "<user-prompt-submit-hook")


def base(home: Path) -> Path:
    return home / ".claude"


def found(home: Path) -> bool:
    return (base(home) / "projects").is_dir() or (base(home) / "skills").is_dir() \
        or (base(home) / "history.jsonl").is_file() or (base(home) / "settings.json").is_file()


def sources(home: Path):
    """(files to read, unreadable {reason: count})"""
    out = []
    root = base(home) / "projects"
    for dp, dn, fn in os.walk(root):
        dn.sort()
        out += [(Path(dp) / f, "transcript") for f in sorted(fn) if f.endswith(".jsonl")]
    hist = base(home) / "history.jsonl"
    if hist.is_file():
        out.append((hist, "history"))
    return out, {}


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b if isinstance(b, str) else str(b.get("text") or "") for b in content
                         if isinstance(b, str) or isinstance(b, dict) and b.get("type") == "text")
    return ""


def parse(fh, path: Path, how: str) -> dict:
    return _history(fh) if how == "history" else _transcript(fh, path)


def _history(fh) -> dict:
    talks, days = {}, Talk("history")
    for n, raw in enumerate(fh):
        try:
            o = json.loads(raw)
            ts = o["timestamp"] / 1000
        except (ValueError, KeyError, TypeError):
            continue
        days.seen(ts)
        sid = o.get("sessionId") or "none"
        t = talks.setdefault(sid, Talk(sid))
        text = str(o.get("display") or "")
        m = re.match(r"/([A-Za-z0-9][\w:.\-]*)(?=\s|$)", text)
        t.prompt("history:%s:%d" % (sid, n), "human", text[m.end():] if m else text)
        if m:
            t.use(m.group(1), ts, "history:%s:%d" % (sid, n), slash=True, by="user")["h"] = 1
    return {"d": days.days, "u": [u for t in talks.values() for u in t.uses]}


def _transcript(fh, path: Path) -> dict:
    side_file = "subagents" in path.parts
    t = Talk(path.stem)
    listing = None
    refused = set()
    for raw in marked_lines(fh, MARKERS):
        if raw.startswith(SKIP):
            continue
        if b'"tool_result"' in raw and b'"type":"text"' not in raw and b"Unknown skill" not in raw:
            m = _STAMP.search(raw, max(0, len(raw) - 1500)) or _STAMP.search(raw)
            if m:
                t.seen(parse_ts(m.group(1).decode("ascii", "replace")))
            continue
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(o, dict):
            continue
        ts = parse_ts(o.get("timestamp"))
        if ts is None:
            continue
        ty = o.get("type")
        if ty not in ("user", "assistant", "attachment", "system"):
            continue
        t.seen(ts)
        side = side_file or bool(o.get("isSidechain"))
        if not side_file and o.get("sessionId"):
            t.conv = o["sessionId"]
        if ty == "assistant":
            for b in (o.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "Skill":
                    name = str((b.get("input") or {}).get("skill") or "").strip().lstrip("/")
                    if name:
                        t.use(name, ts, b.get("id") or o.get("uuid"))
        elif ty == "attachment":
            a = o.get("attachment") or {}
            at = a.get("type")
            if at == "skill_listing":
                if a.get("isInitial") is not False and not side and isinstance(a.get("content"), str):
                    if listing is None or ts >= listing[0]:
                        listing = [ts, a["content"], a.get("names")]
            elif at == "queued_command":
                text = _text(a.get("prompt"))
                org = a.get("origin")
                org = org.get("kind") if isinstance(org, dict) else org
                if a.get("commandMode") in (None, "prompt") and org in (None, "human") and not a.get("isMeta") \
                        and not side and not text.lstrip().startswith("<") and not text.startswith(_MACHINE):
                    t.prompt(o.get("uuid"), "human", text)
                else:
                    t.inject(text)
            elif at == "hook_additional_context":
                c = a.get("content")
                t.inject("\n".join(map(str, c)) if isinstance(c, list) else str(c or ""))
            elif at == "hook_blocking_error":
                b = a.get("blockingError")
                t.inject(str(b.get("blockingError") if isinstance(b, dict) else b or ""))
        elif ty == "system":
            c = o.get("content")
            m = _CMD.search(c) if isinstance(c, str) and c.lstrip().startswith("<command-") else None
            if m and not side:
                _slash(t, o, ts, m.group(1), c)
        else:
            content = (o.get("message") or {}).get("content")
            if isinstance(content, list):
                for b in content:
                    if isinstance(b, dict) and b.get("type") == "tool_result" and "Unknown skill" in str(b.get("content"))[:200]:
                        refused.add(h(b.get("tool_use_id")))
            _user(t, o, ts, _text(content), side)
    r = t.result()
    if refused:
        r["u"] = [u for u in r["u"] if u["i"] not in refused]
    if listing:
        r["l"] = {"t": listing[0], "e": parse_listing(listing[1], listing[2])}
    return r


def _slash(t, o, ts, name, text):
    a = _ARGS.search(text)
    t.prompt(o.get("uuid"), "human", a.group(1) if a else "")
    t.use(name, ts, o.get("uuid"), slash=True, by="user")


def _user(t, o, ts, text, side):
    text = text.strip()
    if not text or o.get("isCompactSummary"):
        return
    org = o.get("origin")
    org = org.get("kind") if isinstance(org, dict) else org
    if text.startswith("<scheduled-task"):
        t.prompt(o.get("uuid"), "system", text)
        return
    if o.get("isMeta") or o.get("sourceToolUseID") or org not in (None, "human"):
        t.inject(text)
        return
    m = _CMD.search(text) if text.startswith("<command-") else None
    if m:
        if side:
            t.use(m.group(1), ts, o.get("uuid"), slash=True, by="agent")
        else:
            _slash(t, o, ts, m.group(1), text)
        return
    rest = _REMINDER.sub("", text).strip()
    if not rest or rest.startswith(_MACHINE):
        t.inject(text)
        return
    program = str(o.get("entrypoint") or "").startswith("sdk")
    t.prompt(o.get("uuid"), "agent" if side else "program" if program else "human", rest)
    for r in _REMINDER.findall(text):
        t.inject(r)


def parse_listing(content: str, names=None) -> dict:
    """{name: [cut, shown_chars, shown text]}"""
    marks = []
    if isinstance(names, list) and names:
        pos = 0
        for n in names:
            m = re.compile(r"(?m)^- " + re.escape(str(n)) + r"(?: \([^)\n]*\))?(?::[ \t]?|[ \t]*$)").search(content, pos)
            if m:
                marks.append((str(n), m.start(), m.end()))
                pos = m.end()
    else:
        for m in re.finditer(r"(?m)^- ([A-Za-z0-9_][\w.\-]*(?::[\w.\-]+)?)(?: \([^)\n]*\))?(?::[ \t]|:?$)", content):
            marks.append((m.group(1), m.start(), m.end()))
    out = {}
    for k, (n, _, b) in enumerate(marks):
        last = k + 1 == len(marks)
        d = content[b:] if last else content[b:marks[k + 1][1]]
        if last:
            d = d.split("\n\n")[0]
        d = d.strip()
        cut = d.endswith(("…", "..."))
        out[n] = [int(cut), len(d.rstrip("….").rstrip() if cut else d), clean(d)]
    return out


# ---------------------------------------------------------------- installed
def _project_dirs(home: Path):
    """Folders where sessions ran, taken from the newest transcript of each project."""
    seen = {}
    for d in subdirs(base(home) / "projects"):
        try:
            fs = sorted(d.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:2]
        except OSError:
            continue
        for f in fs:
            try:
                with open(f, "rb") as fh:
                    m = re.search(rb'"cwd":\s*("(?:[^"\\]|\\.)*")', fh.read(1 << 20))
                if m:
                    p = Path(json.loads(m.group(1)))
                    for q in [p, *p.parents]:
                        if q == home or q == q.parent:
                            break
                        seen[os.path.normcase(str(q))] = q
                        if (q / ".git").exists():
                            break
                    break
            except (OSError, ValueError):
                continue
    return list(seen.values())


def installed(home: Path, assets: Path) -> list:
    b = base(home)
    out = skills_in(b / "skills", "user")
    for bucket in subdirs(b / "skills" / "synced"):
        man = read_json(bucket / "manifest.json", {}) or {}
        by_name = {str(x.get("name")): x for x in man.get("skills") or [] if isinstance(x, dict)} \
            if isinstance(man, dict) else {}
        for e in skills_in(bucket, "user", "anthropic-skills"):
            e["synced"] = by_name.get(e["name"]) or {}
            out.append(e)
    for f in sorted((b / "commands").rglob("*.md")) if (b / "commands").is_dir() else []:
        e = skill_entry(f, f.stem, "user", kind="command")
        if e:
            out.append(e)
    enabled = {}
    for n in ("settings.json", "settings.local.json"):
        v = (read_json(b / n, {}) or {}).get("enabledPlugins")
        if isinstance(v, dict):
            enabled.update(v)
    inst = (read_json(b / "plugins" / "installed_plugins.json", {}) or {}).get("plugins")
    known = read_json(b / "plugins" / "known_marketplaces.json", {}) or {}
    for mk in subdirs(b / "plugins" / "cache"):
        src = (known.get(mk.name) or {}).get("source") or {}
        repo = src.get("repo") or src.get("url") or ""
        for pl in subdirs(mk):
            key = "%s@%s" % (pl.name, mk.name)
            rec = inst.get(key) if isinstance(inst, dict) else None
            ver = None
            if isinstance(rec, list) and rec:
                vs = [str(r.get("version")) for r in rec if isinstance(r, dict)]
                ver = next((pl / v for v in vs if (pl / v).is_dir()), None)
            ver = ver or newest_version(pl)
            if not ver:
                continue
            off = enabled.get(key) is False or (isinstance(inst, dict) and not rec)
            man = read_json(ver / ".claude-plugin" / "plugin.json", {}) or {}
            more = {"status": "disabled" if off else "installed", "author": author_name(man), "root": ver,
                    "market": repo or mk.name}
            pv = str(man.get("version") or ver.name)
            es = skills_in(ver / "skills", "plugin", pl.name, **more)
            for f in sorted((ver / "commands").glob("*.md")) if (ver / "commands").is_dir() else []:
                if not f.name.startswith("_"):
                    e = skill_entry(f, f.stem, "plugin", pl.name, **more)
                    if e:
                        e["kind"] = "command"
                        es.append(e)
            for e in es:
                e["version"] = pv
            out += es
    for p in _project_dirs(home):
        out += skills_in(p / ".claude" / "skills", "project")
        cd = p / ".claude" / "commands"
        for f in sorted(cd.glob("*.md")) if cd.is_dir() else []:
            e = skill_entry(f, f.stem, "project", kind="command")
            if e:
                out.append(e)
    j = read_json(assets / "builtins" / "claude.json", [])
    for c in (j.get("commands") if isinstance(j, dict) else j) or []:
        if isinstance(c, dict) and c.get("name"):
            out.append(builtin("/" + str(c["name"]).lstrip("/"), str(c.get("description") or ""), "command"))
    return out


def builtin(name, desc, kind):
    return {"name": name, "alias": None, "plugin": None, "kind": kind, "place": "builtin", "status": "installed",
            "file": None, "fm": {}, "meta": {}, "version": None, "updated": None,
            "hash": h(desc)[:10], "description": desc}


def invoke(e) -> str:
    n = e["name"].lstrip("/")
    return "/%s:%s" % (e["plugin"], n) if e["plugin"] else "/" + n
