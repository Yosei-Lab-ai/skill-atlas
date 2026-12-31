"""Codex: ~/.codex. It keeps no invocation record; a use is a read of the skill's SKILL.md."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .common import (Talk, author_name, marked_lines, newest_version, parse_ts, plugin_of, read_json, read_text,
                     skill_reads, skills_in, subdirs)

ID, NAME, UNIT = "codex", "Codex", "read"
MAKER = ("openai",)
MARKERS = (b"SKILL.md", b'"UserMessage"', b'"user_message"', b'"HookPrompt"', b'"session_meta"', b"<skill>",
           b'"task_started"', b'"task_complete"', b'call_output"')
_OUTPUT = re.compile(rb'call_output"')
_CALL = re.compile(rb'"call_id":\s*"([^"]+)"')
_MISSING = re.compile(r"cannot find path|no such file|PathNotFound|FileNotFound|ENOENT|does not exist|cannot open|"
                      r"cannot find the (?:file|path)|\u5b58\u5728\u3057\u306a\u3044|\u898b\u3064\u304b\u308a\u307e\u305b\u3093", re.I)
_AGENT_THREADS = ("subagent", "guardian_review", "agent_created_thread", "agent_forked_thread")
_MACHINE = ("<environment_context", "<user_instructions", "# AGENTS.md instructions", "<recommended_plugins", "<turn_aborted",
            "<hook_prompt", "<codex_delegation", "<heartbeat", "<user_action", "<subagent_notification",
            "The following is the Codex agent history")
_REQUEST = re.compile(r"(?m)^#+ My request for Codex:?\s*$")


def base(home: Path) -> Path:
    return home / ".codex"


def found(home: Path) -> bool:
    b = base(home)
    return any((b / n).exists() for n in ("sessions", "archived_sessions", "config.toml", "skills"))


def sources(home: Path):
    best = {}
    for root in ("sessions", "archived_sessions"):
        for dp, dn, fn in os.walk(base(home) / root):
            dn.sort()
            for f in sorted(fn):
                if not f.startswith("rollout-") or not f.endswith((".jsonl", ".jsonl.zst")):
                    continue
                p = Path(dp) / f
                z = f.endswith(".zst")
                key = f[:-4] if z else f
                # the same file can exist packed and unpacked, or live and archived: read one, unpacked first
                try:
                    empty = p.stat().st_size == 0
                except OSError:
                    empty = True
                rank = (empty, z, root != "sessions")
                if key not in best or rank < best[key][0]:
                    best[key] = (rank, p, "zst" if z else "plain")
    return [(p, how) for _, p, how in (best[k] for k in sorted(best))], {}


def _content(c):
    """(text, names given as skill items)"""
    if isinstance(c, str):
        return c, []
    texts, names = [], []
    for b in c or []:
        if isinstance(b, dict):
            if b.get("type") == "skill" and b.get("name"):
                names.append((str(b["name"]), str(b.get("path") or "")))
            elif isinstance(b.get("text"), str):
                texts.append(b["text"])
    return "\n".join(texts), names


def parse(fh, path: Path, how: str) -> dict:
    t = Talk(re.sub(r"\.jsonl(\.zst)?$", "", path.name))
    thread = "human"
    meta_done = False
    modern = False
    reads = {}  # call id -> uses made by that call, until its output is seen
    waiting = []  # <skill> blocks can be written just before the message they belong to

    def flush():
        for nm, plug, ts, uid in waiting:
            t.use(nm, ts, uid, plug, by={"human": "user", "system": "system", "agent": "agent"}.get(t.kind, "unknown"))
        waiting.clear()

    for raw in marked_lines(fh, MARKERS):
        head = raw[:600]
        if _OUTPUT.search(head):
            m = _CALL.search(head) if reads else None
            us = reads.pop(m.group(1).decode("utf-8", "replace"), None) if m else None
            if us:
                _drop_failed(t, us, raw)
            continue
        if b'"type":"compacted"' in head or b'"type":"world_state"' in head:
            continue
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(o, dict):
            continue
        p = o.get("payload")
        ts = parse_ts(o.get("timestamp"))
        if not isinstance(p, dict) or ts is None:
            continue
        t.seen(ts)
        ty, pt = o.get("type"), p.get("type")
        if waiting and ts - waiting[0][2] > 10:
            flush()
        if ty == "session_meta":
            if not meta_done:  # a forked thread repeats its parent's header further down
                meta_done = True
                t.conv = p.get("id") or p.get("session_id") or t.conv
                src, th = p.get("source"), p.get("thread_source")
                if isinstance(src, dict) or th in _AGENT_THREADS:
                    thread = "agent"
                elif src == "exec":
                    thread = "program"
        elif ty == "event_msg" and pt in ("item_completed", "user_message"):
            it = p.get("item") if pt == "item_completed" else {"type": "UserMessage", "content": p.get("message")}
            if not isinstance(it, dict):
                continue
            if pt == "user_message" and modern:
                continue
            if it.get("type") == "HookPrompt":
                t.inject("\n".join(str(f.get("text") or "") for f in it.get("fragments") or [] if isinstance(f, dict)))
            elif it.get("type") == "UserMessage":
                modern = modern or pt == "item_completed"
                text, names = _content(it.get("content"))
                text = text.strip()
                m = None
                for m in _REQUEST.finditer(text):
                    pass
                if m:
                    text = text[m.end():].strip()
                kind = thread
                if re.match(r"Automation: .*\nAutomation ID:", text):
                    kind = "system"
                elif text.startswith(_MACHINE):
                    kind = "system" if thread != "agent" else "agent"
                key = "%s:%s:%s" % (p.get("turn_id") or t.conv, it.get("id") or "", o.get("ordinal") if not it.get("id") else "")
                if not text and not names:
                    text = ""
                t.prompt(key if it.get("id") or p.get("turn_id") else key + str(ts), kind, text)
                flush()
                for n, pa in names:
                    t.use(_dir_name(pa) or n.split(":")[-1], ts, "%s:%s" % (key, n), plugin_of(pa),
                          by="user" if kind == "human" else "unknown" if kind == "program" else kind)
        elif ty == "response_item":
            if pt in ("function_call", "custom_tool_call", "local_shell_call"):
                if p.get("name") == "apply_patch":
                    continue
                s = p.get("arguments") if p.get("arguments") is not None else p.get("input")
                if s is None:
                    s = p.get("action")
                if isinstance(s, str) and s.startswith("{"):
                    try:
                        s = json.loads(s)
                    except ValueError:
                        pass
                text = "\n".join(_strings(s)) if not isinstance(s, str) else s
                for n, plug, sure in skill_reads(text) or []:
                    u = t.use(n, ts, "%s:%s" % (p.get("call_id") or p.get("id") or (t.conv, ts), n), plug, sure)
                    if p.get("call_id"):
                        reads.setdefault(p["call_id"], []).append(u)
            elif pt == "message" and p.get("role") == "user":
                text, _ = _content(p.get("content"))
                for m in re.finditer(r"(?s)^\s*<skill>\s*<name>([^<]+)</name>\s*<path>([^<]*)</path>", text):
                    pa = m.group(2)
                    waiting.append((_dir_name(pa) or m.group(1).split(":")[-1], plugin_of(pa), ts,
                                    "%s:%s" % (p.get("id") or (t.conv, ts), m.group(1))))
    flush()
    return t.result()


def _drop_failed(t, us, raw: bytes):
    """A read that ended in 'no such file' for that very skill is not a use."""
    try:
        text = "\n".join(_strings((json.loads(raw).get("payload") or {}).get("output")))
    except (ValueError, AttributeError):
        return
    lost = set(_missing_skills(text))
    for u in us:
        if u["n"] in lost:
            t.uses.remove(u)
            if u in t.pending:
                t.pending.remove(u)


def _missing_skills(text):
    """The skills whose SKILL.md an error message names: right after the message or right before it."""
    for m in _MISSING.finditer(text):
        after, before = (re.sub(r"\s*\n[\s|]*", "", x) for x in (text[m.end():m.end() + 400], text[max(0, m.start() - 400):m.start()]))
        x = re.match(r"(?: or directory)?[\s:,(]*(?:open|path)?\s*\\*[\"'][^\"'\n]*?([^\\/\"']+)[\\/]+SKILL\.md", after) or \
            re.search(r"([^\\/\"']+)[\\/]+SKILL\.md\\*[\"']?[\s:]*(?:\u304c|\u306f)?\s*$", before)
        if x:
            yield x.group(1)


def _dir_name(path: str):
    m = re.search(r"([^\\/]+)[\\/]+SKILL\.md$", path.strip())
    return m.group(1) if m else None


def _strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from _strings(x)
    elif isinstance(v, list):
        # an argv list is one command
        if v and all(isinstance(x, str) for x in v):
            yield " ".join(v)
        else:
            for x in v:
                yield from _strings(x)


# ---------------------------------------------------------------- installed
def _config(home: Path):
    """(plugins switched off, skill paths switched off, project folders) from config.toml."""
    off, off_paths, projects = set(), set(), []
    try:
        text = read_text(base(home) / "config.toml")
    except OSError:
        return off, off_paths, projects
    section, path, enabled = "", None, True

    def close():
        if section == "skills.config" and path and not enabled:
            off_paths.add(os.path.normcase(os.path.normpath(path)))
        m = re.match(r"""plugins\.(?:"([^"]+)"|'([^']+)')$""", section)
        if m and not enabled:
            off.add(m.group(1) or m.group(2))

    for ln in text.splitlines():
        m = re.match(r"\s*\[\[?(.+?)\]\]?\s*(?:#.*)?$", ln)
        if m:
            close()
            section, path, enabled = m.group(1).strip(), None, True
            q = re.match(r"""projects\.(?:"((?:[^"\\]|\\.)+)"|'([^']+)')$""", section)
            if q:
                projects.append(Path(q.group(2) or re.sub(r"\\(.)", r"\1", q.group(1))))
            continue
        if re.match(r"\s*enabled\s*=\s*false\b", ln):
            enabled = False
        m = re.match(r"""\s*path\s*=\s*(?:"((?:[^"\\]|\\.)*)"|'([^']*)')""", ln)
        if m:
            path = m.group(2) or re.sub(r"\\(.)", r"\1", m.group(1) or "")
    close()
    return off, off_paths, projects


def installed(home: Path, assets: Path) -> list:
    b = base(home)
    off, off_paths, projects = _config(home)
    out = [e for e in skills_in(b / "skills", "user") if not e["name"].startswith(".")]
    out += skills_in(b / "skills" / ".system", "builtin")
    out += skills_in(home / ".agents" / "skills", "user")
    for mk in subdirs(b / "plugins" / "cache"):
        for pl in subdirs(mk):
            ver = newest_version(pl)
            if not ver:
                continue
            man = read_json(ver / ".codex-plugin" / "plugin.json", {}) or {}
            for e in skills_in(ver / "skills", "plugin", pl.name, author=author_name(man), root=ver, market=mk.name,
                               status="disabled" if "%s@%s" % (pl.name, mk.name) in off else "installed"):
                e["version"] = str(man.get("version") or ver.name)
                out.append(e)
    for p in projects:
        if os.path.normcase(str(p)) != os.path.normcase(str(home)):
            for sub in (".agents", ".codex"):
                out += skills_in(p / sub / "skills", "project")
    for e in out:
        f = os.path.normcase(os.path.normpath(str(e["file"])))
        if f in off_paths or os.path.dirname(f) in off_paths:
            e["status"] = "disabled"
    return out


def invoke(e) -> str:
    return "$%s:%s" % (e["plugin"], e["name"]) if e["plugin"] else "$" + e["name"]
