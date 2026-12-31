"""AGY (Google Antigravity): ~/.gemini. A use is a read of the skill's SKILL.md."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .common import (Talk, author_name, marked_lines, parse_ts, read_json, skill_entry, skill_reads, skills_in,
                     subdirs)

ID, NAME, UNIT = "agy", "AGY", "read"
MAKER = ("google", "google llc", "google deepmind", "google chrome", "chrome devtools team")
MARKERS = (b"SKILL.md", b'"USER_INPUT"', b'"SYSTEM_MESSAGE"')
_REQUEST = re.compile(r"<USER_REQUEST>(.*?)</USER_REQUEST>", re.S)
_FILE_TOOLS = ("read_file", "view_file")
_SHELL_TOOLS = ("run_command", "run_terminal_command")


def base(home: Path) -> Path:
    return home / ".gemini"


def roots(home: Path) -> list:
    """The desktop app, the command line version and the IDE each keep their own folder."""
    return [d for d in (base(home) / n for n in ("antigravity", "antigravity-cli", "antigravity-ide")) if d.is_dir()]


def found(home: Path) -> bool:
    root = base(home)
    return bool(roots(home)) or any((root / name).exists() for name in
                                    ("config/skills.json", "config/skills", "skills", "config/plugins"))


def sources(home: Path):
    """One conversation counts as one file. Undecoded stores count only when no transcript exists for them."""
    out, brains, conv, empty = [], set(), set(), set()
    for root in roots(home):
        try:
            conv |= {p.stem for p in (root / "conversations").iterdir() if p.suffix in (".pb", ".db")}
        except OSError:
            pass
        for d in subdirs(root / "brain"):
            if d.name in brains:
                continue
            logs = d / ".system_generated" / "logs"
            f = next((logs / n for n in ("transcript_full.jsonl", "transcript.jsonl") if (logs / n).is_file()), None)
            if f:
                out.append((f, "transcript"))
                brains.add(d.name)
            else:
                empty.add(d.name)
    counts = {"no_transcript": len(empty - brains - conv), "unsupported_format": len(conv - brains)}
    return out, {k: n for k, n in counts.items() if n}


def parse(fh, path: Path, how: str) -> dict:
    conv = path.parents[2].name
    t = Talk(conv)
    for raw in marked_lines(fh, MARKERS):
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(o, dict):
            continue
        ts = parse_ts(o.get("created_at"))
        if ts is None:
            continue
        t.seen(ts)
        ty, text = o.get("type"), o.get("content")
        text = text if isinstance(text, str) else ""
        step = "%s:%s" % (conv, o.get("step_index"))
        if ty == "USER_INPUT":
            m = _REQUEST.search(text)
            body = m.group(1) if m else re.sub(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", "", text, flags=re.S)
            t.prompt(step, "human" if o.get("source") == "USER_EXPLICIT" else "system", body.strip())
        elif ty == "SYSTEM_MESSAGE":
            if t.kind is None and "[Message]" in text and "sender=" in text:
                t.prompt(step, "agent", text)  # a helper agent starts from another agent's message
            else:
                t.inject(text)
        elif ty == "PLANNER_RESPONSE":
            for k, tc in enumerate(o.get("tool_calls") or []):
                if not isinstance(tc, dict):
                    continue
                name, args = tc.get("name"), tc.get("args")
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        args = {"CommandLine": args}
                if not isinstance(args, dict):
                    continue
                if name in _FILE_TOOLS:
                    s = str(args.get("Path") or args.get("AbsolutePath") or args.get("path") or "")
                    hits = skill_reads(s, direct=True)
                elif name in _SHELL_TOOLS:
                    hits = skill_reads(str(args.get("CommandLine") or args.get("command") or ""))
                else:
                    continue
                for n, plug, sure in hits or []:
                    t.use(n, ts, "%s:%d:%s" % (step, k, n), plug, sure)
    return t.result()


# ---------------------------------------------------------------- installed
def installed(home: Path, assets: Path) -> list:
    b = base(home)
    out = [e for r in roots(home) for e in skills_in(r / "builtin" / "skills", "builtin")]
    for d in (b / "config" / "skills", b / "skills", b / "antigravity" / "skills"):
        out += skills_in(d, "user")
    conf = (read_json(b / "config" / "config.json", {}) or {}).get("plugins") or {}
    for pl in subdirs(b / "config" / "plugins"):
        man = read_json(pl / "plugin.json", {}) or {}
        c = conf.get(pl.name) if isinstance(conf.get(pl.name), dict) else {}
        src = c.get("installedFrom") or {}
        for e in skills_in(pl / "skills", "plugin", pl.name, author=author_name(man), root=pl,
                           market=str(src.get("marketplace") or ""),
                           status="disabled" if c.get("enabled") is False else "installed"):
            e["version"] = str(man.get("version") or src.get("version") or "") or None
            out.append(e)
    for x in (read_json(b / "config" / "skills.json", {}) or {}).get("entries") or []:
        p = x.get("path") if isinstance(x, dict) else None
        if not isinstance(p, str):
            continue
        q = Path(os.path.expanduser(p))
        if not q.is_absolute():
            q = b / "config" / q
        if (q / "SKILL.md").is_file():
            e = skill_entry(q / "SKILL.md", q.name, "user")
            if e:
                out.append(e)
        else:
            out += skills_in(q, "user")
    return out


def invoke(e) -> str:
    return e["name"]
