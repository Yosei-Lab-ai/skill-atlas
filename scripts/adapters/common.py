"""Helpers shared by the readers. Standard library only."""
from __future__ import annotations

import calendar
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

CHUNK = 1 << 22
SURVEY_LIMIT = 8  # one call that names this many skills is a survey, not a use


# ---------------------------------------------------------------- small things
def h(*parts) -> str:
    """Short one-way key. Raw ids and paths never reach the cache or the output."""
    s = "\0".join(str(p) for p in parts)
    return hashlib.blake2b(s.encode("utf-8", "surrogatepass"), digest_size=8).hexdigest()


_TS = re.compile(r"(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d)(?::(\d\d)(\.\d+)?)?\s*(Z|[+-]\d\d:?\d\d)?$")


def parse_ts(value):
    """ISO text -> epoch seconds. A time without an offset is read as UTC."""
    if not isinstance(value, str):
        return None
    m = _TS.match(value.strip())
    if not m:
        return None
    y, mo, d, hh, mi, ss, frac, off = m.groups()
    try:
        t = calendar.timegm((int(y), int(mo), int(d), int(hh), int(mi), int(ss or 0)))
        datetime(int(y), int(mo), int(d), int(hh), int(mi))
    except (ValueError, OverflowError):
        return None
    if off and off != "Z":
        o = off.replace(":", "")
        delta = int(o[1:3]) * 3600 + int(o[3:5]) * 60
        t -= delta if o[0] == "+" else -delta
    return t + float(frac or 0)


def local_day(ts) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def local_iso(ts):
    if ts is None:
        return None
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


def read_text(path) -> str:
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    return data.decode("utf-8-sig", "replace")


def read_json(path, default=None):
    try:
        return json.loads(read_text(path))
    except (OSError, ValueError):
        return default


def subdirs(path: Path) -> list:
    try:
        return sorted((p for p in Path(path).iterdir() if p.is_dir()), key=lambda p: p.name)
    except OSError:
        return []


# ---------------------------------------------------------------- YAML front matter
def _unquote(v: str) -> str:
    if len(v) >= 2 and v[0] == v[-1] == '"':
        body = re.sub(r"\\\n\s*", "", v[1:-1])
        table = {"n": "\n", "t": "\t", "r": "\r", "0": "\0"}

        def esc(m):
            c = m.group(1)
            if c[0] in "xuU" and len(c) > 1:
                return chr(int(c[1:], 16))
            return table.get(c, c)
        return re.sub(r"\\(x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}|.)", esc, body)
    if len(v) >= 2 and v[0] == v[-1] == "'":
        return v[1:-1].replace("''", "'")
    return v


def _closed(v: str) -> bool:
    if v[0] == '"':
        return bool(re.match(r'"(?:[^"\\]|\\.)*"\s*(?:#.*)?$', v, re.S))
    return bool(re.match(r"'(?:[^']|'')*'\s*(?:#.*)?$", v, re.S))


def _fold(lines) -> str:
    out = ""
    blanks = 0
    prev_more = True
    for ln in lines:
        if not ln.strip():
            blanks += 1
            continue
        more = ln[0] in " \t"
        if out:
            if blanks:
                out += "\n" * (blanks + (1 if more or prev_more else 0))
            else:
                out += "\n" if more or prev_more else " "
        out += ln
        blanks, prev_more = 0, more
    return out


def _yaml_map(lines) -> dict:
    out: dict = {}
    i = 0
    while i < len(lines):
        ln = lines[i]
        i += 1
        m = re.match(r"""([^\s#'"\-][^:]*|"[^"]*"|'[^']*'):(?:\s+(.*)|\s*)$""", ln)
        if not m:
            continue
        key, val = _unquote(m.group(1).strip()), (m.group(2) or "").strip()
        block = []
        while i < len(lines) and (not lines[i].strip() or lines[i][0] in " \t"):
            block.append(lines[i])
            i += 1
        bm = re.match(r"([|>])([+-]?\d?[+-]?)\s*(?:#.*)?$", val)
        if bm:
            first = next((b for b in block if b.strip()), "")
            digit = re.search(r"\d", bm.group(2))
            ind = int(digit.group()) if digit else len(first) - len(first.lstrip())
            body = [b[ind:] if b.strip() else "" for b in block]
            text = "\n".join(body) if bm.group(1) == "|" else _fold(body)
            out[key] = text.strip("\n")
        elif val and val[0] in "\"'":
            k = 0
            while not _closed(val) and k < len(block):
                piece = block[k].strip()
                if not piece:
                    val += "\n"
                else:
                    val += piece if val.endswith("\n") else ("\n" + piece if val.endswith("\\") else " " + piece)
                k += 1
            q = re.match(r"""("(?:[^"\\]|\\.)*"|'(?:[^']|'')*')""", val, re.S)
            out[key] = _unquote(q.group(1) if q else val)
        elif val and not val.startswith("#"):
            if val[0] in "[{":
                out[key] = val
                continue
            parts = [re.sub(r"\s+#.*$", "", val)] + [b.strip() for b in block]
            out[key] = _fold(parts)
        else:
            body = [b for b in block if b.strip() and not b.lstrip().startswith("#")]
            if body and not body[0].lstrip().startswith("- "):
                ind = len(body[0]) - len(body[0].lstrip())
                if re.match(r"\s*[^\s:]+:(\s|$)", body[0]):
                    out[key] = _yaml_map([b[ind:] if b.strip() else "" for b in block])
                else:
                    out[key] = _fold([b.strip() for b in block])
            else:
                out[key] = ""
    return out


def front_matter(text: str) -> dict:
    """The YAML subset that SKILL.md files use: plain, quoted, | and > values, nested maps."""
    lines = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines or lines[0].rstrip() != "---":
        return {}
    for i in range(1, len(lines)):
        if lines[i].rstrip() in ("---", "..."):
            return _yaml_map([ln.rstrip() for ln in lines[1:i]])
    return {}


# ---------------------------------------------------------------- streaming
def marked_lines(fh, markers):
    """Yield whole lines that contain a marker, without decoding the other lines."""
    carry = []
    while True:
        chunk = fh.read(CHUNK)
        if chunk:
            cut = chunk.rfind(b"\n") + 1
            if not cut:
                carry.append(chunk)
                continue
            carry.append(chunk[:cut])
            buf = b"".join(carry)
            carry = [chunk[cut:]]
        else:
            buf = b"".join(carry)
            if not buf:
                return
        spans = set()
        for mk in markers:
            pos = buf.find(mk)
            while pos >= 0:
                a = buf.rfind(b"\n", 0, pos) + 1
                b = buf.find(b"\n", pos)
                b = len(buf) if b < 0 else b
                spans.add((a, b))
                pos = buf.find(mk, b)
        for a, b in sorted(spans):
            yield buf[a:b]
        if not chunk:
            return


class ZstdMissing(Exception):
    pass


_HELPER = r"""
import sys,struct
from compression import zstd
i,o=sys.stdin.buffer,sys.stdout.buffer
while True:
    n=i.read(4)
    if len(n)<4: break
    p=i.read(struct.unpack('>I',n)[0]).decode('utf-8','surrogatepass')
    try:
        with zstd.open(p,'rb') as f:
            while True:
                c=f.read(1<<22)
                if not c: break
                o.write(struct.pack('>i',len(c)));o.write(c)
        o.write(struct.pack('>i',0))
    except Exception:
        o.write(struct.pack('>i',-1))
    o.flush()
"""


class _HelperStream:
    def __init__(self, proc):
        self.proc, self.left, self.done = proc, 0, False

    def _need(self, n):
        data = self.proc.stdout.read(n)
        if len(data) < n:
            self.done = True
            raise OSError("helper stopped")
        return data

    def read(self, _size=-1):
        if self.done:
            return b""
        n = struct.unpack(">i", self._need(4))[0]
        if n <= 0:
            self.done = True
            if n < 0:
                raise OSError("damaged file")
            return b""
        return self._need(n)

    def close(self):
        try:
            while not self.done:
                self.read()
        except OSError:
            pass


class _CliStream:
    def __init__(self, proc):
        self.proc = proc
        self.eof = False

    def read(self, size=-1):
        data = self.proc.stdout.read(size)
        if not data and not self.eof:
            self.eof = True
            if self.proc.wait() != 0:
                raise OSError("damaged file")
        return data

    def close(self):
        self.proc.stdout.close()
        self.proc.wait()


class Zstd:
    """compression.zstd, then zstandard, then the zstd program, then another Python that has it."""

    def __init__(self):
        self.how = None
        self.proc = None
        self.exe = None
        self.flags = {"creationflags": 0x08000000} if os.name == "nt" else {}

    def pick(self) -> str:
        if self.how:
            return self.how
        try:
            from compression import zstd  # noqa: F401
            self.how = "stdlib"
            return self.how
        except ImportError:
            pass
        try:
            import zstandard  # noqa: F401
            self.how = "zstandard"
            return self.how
        except ImportError:
            pass
        self.exe = shutil.which("zstd")
        if self.exe:
            self.how = "program"
            return self.how
        self.exe = self._other_python()
        self.how = "other_python" if self.exe else "none"
        return self.how

    def _other_python(self):
        found = []
        if os.name == "nt" and shutil.which("py"):
            try:
                txt = subprocess.run(["py", "-0p"], capture_output=True, stdin=subprocess.DEVNULL,
                                     timeout=20, **self.flags).stdout.decode("utf-8", "replace")
                found += re.findall(r"([A-Za-z]:\\.*?python[\d.]*\.exe)", txt)
            except (OSError, subprocess.SubprocessError):
                pass
        for n in ("python3.16", "python3.15", "python3.14", "python3", "python"):
            p = shutil.which(n)
            if p:
                found.append(p)
        for p in dict.fromkeys(found):
            if "WindowsApps" in p or os.path.normcase(p) == os.path.normcase(sys.executable):
                continue
            try:
                r = subprocess.run([p, "-I", "-c", "from compression import zstd"], capture_output=True,
                                   stdin=subprocess.DEVNULL, timeout=20, **self.flags)
                if r.returncode == 0:
                    return p
            except (OSError, subprocess.SubprocessError):
                continue
        return None

    def open(self, path):
        how = self.pick()
        if how == "stdlib":
            from compression import zstd
            return zstd.open(path, "rb")
        if how == "zstandard":
            import zstandard
            return zstandard.ZstdDecompressor().stream_reader(open(path, "rb"), read_across_frames=True,
                                                              closefd=True)
        if how == "program":
            return _CliStream(subprocess.Popen([self.exe, "-dcq", "--", str(path)], stdin=subprocess.DEVNULL,
                                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **self.flags))
        if how == "other_python":
            if self.proc is None or self.proc.poll() is not None:
                self.proc = subprocess.Popen([self.exe, "-I", "-c", _HELPER], stdin=subprocess.PIPE,
                                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **self.flags)
            name = str(path).encode("utf-8", "surrogatepass")
            self.proc.stdin.write(struct.pack(">I", len(name)) + name)
            self.proc.stdin.flush()
            return _HelperStream(self.proc)
        raise ZstdMissing()

    def close(self):
        if self.proc is not None:
            self.proc.stdin.close()
            self.proc.stdout.close()
            self.proc.wait()
            self.proc = None


# ---------------------------------------------------------------- reading SKILL.md through a tool
_PATH = re.compile(r"((?:[^\s'\"`,;|<>(){}\[\]$*?=]*[\\/])?)(?<![^\s'\"`,;|<>()\[\]{=@\\/])"
                   r"([A-Za-z0-9_][A-Za-z0-9_.\-]*)[\\/]+SKILL\.md")
_SEP = re.compile(r";|\n|&&|\|\||(?<!\\)\\n|\|")
_READ = re.compile(r"get-content|(?<![\w\-\\/.])(?:gc|cat|type|sed|(?-i:head)|tail|less|more|bat|nl|awk)(?![\w\-\\/.])|readfile|"
                   r"read_text|read_bytes\(\)\.decode|open\(|readalltext|readalllines|read_file|view_file", re.I)
_NOT = re.compile(r"--[a-z][\w-]*[= ]\s*\\*['\"]?$|(?<![\w\-\\/.])(?:git|gh|rg|grep|cp|mv|rm|copy|move|del|ls|dir|cmp|diff|wc|"
                  r"stat|test|mkdir|touch|echo)(?![\w\-\\/.])|set-content|add-content|out-file|copy-item|move-item|"
                  r"remove-item|select-string|test-path|get-filehash|get-childitem|get-item|new-item|write_text|"
                  r"repository_full_name|fetch_file|sha256|sha1|md5|(?:add|update|delete) file:", re.I)


_MAIL = re.compile(r"[\w.+\-]+@[\w\-]+\.[\w.\-]+")
_ABS = re.compile(r"(?:\b[A-Za-z]:[\\/]|\\\\[\w.\-]+\\|(?<![\w/:.~])/(?:Users|home|root|srv|opt|var|private|mnt|Volumes)/)"
                  r"[^\s\"'`,;)<>\]、。）」]*")


def clean(text: str) -> str:
    return _MAIL.sub("[mail]", _ABS.sub("[path]", text))


def plugin_of(prefix: str):
    """The plugin name when a path points into a plugin folder."""
    parts = [p for p in re.split(r"[\\/]+", prefix) if p]
    low = [p.lower() for p in parts]
    if "skills" not in low:
        return None
    k = len(low) - 1 - low[::-1].index("skills")
    if "plugins" in low[:k]:
        j = len(low[:k]) - 1 - low[:k][::-1].index("plugins")
        rest = parts[j + 1:k]
        if rest and rest[0].lower() == "cache" and len(rest) >= 3:
            return rest[2]
        if len(rest) == 1 and rest[0].lower() not in ("cache", "marketplaces"):
            return rest[0]
    return None


def named_skills(text: str) -> set:
    return {m.group(2).lower() for m in _PATH.finditer(text)}


def skill_reads(text: str, direct: bool = False):
    """[(name, plugin, sure)] for every SKILL.md the call reads. None when the call is a survey.

    direct: the tool itself is a file reader. sure: the path has a skills folder in it.
    """
    if "SKILL.md" not in text:
        return []
    if len(named_skills(text)) >= SURVEY_LIMIT:
        return None
    if "*** Begin Patch" in text or not (direct or _READ.search(text)):
        return []
    out, hashing = {}, "hashlib" in text  # a script that only takes checksums of the files
    for m in _PATH.finditer(text):
        name = m.group(2)
        if name.lower() in ("skills", "skill"):
            continue
        if not direct:
            start = 0
            for s in _SEP.finditer(text, max(0, m.start() - 4000), m.start()):
                start = s.end()
            before = text[start:m.start()]
            # the last command word before the path decides
            r = [x.end() for x in _READ.finditer(before)]
            n = [x.end() for x in _NOT.finditer(before)]
            if n and (not r or n[-1] > r[-1]) or not r and hashing:
                continue
            # no command word next to it: a file list when the path is in quotes, else only prose about the file
            if not r and not re.search(r"[\"'][^\"'`\n]*$", text[max(0, m.start() - 300):m.start()]):
                continue
        prefix = m.group(1)
        sure = bool(re.search(r"(?:^|[\\/])\.?skills[\\/]", prefix, re.I))
        out.setdefault((name, plugin_of(prefix)), sure)
    return [(n, p, s) for (n, p), s in out.items()]


# ---------------------------------------------------------------- who asked, what followed
CORRECTION = re.compile(
    r"違う|違います|違って|ちがう|そうじゃな|そうではな|じゃなくて|ではなくて|やり直|やりなお|間違|まちが|直して|"
    r"戻して|元に戻|言ったはず|言ったでしょ|言ってない|頼んでない|何度も|何回も|意味がない|勝手に|"
    r"\bwrong\b|\bincorrect\b|\bnot what i\b|\bi (?:said|asked|told you)\b|\bredo\b|\bundo\b|\brevert\b|"
    r"\btry again\b|\bdo it again\b|\bthat'?s not\b|\bthat is not\b|\bnot right\b|\byou (?:missed|forgot|broke)\b|"
    r"\bfix (?:it|this|that)\b|^\s*no[,.! ]", re.I)


def mentions(name: str, text: str) -> bool:
    """Whole-name match; Japanese letters next to a name do not hide it."""
    text = text.lower()
    for c in {name.lower(), name.split(":")[-1].lower()}:
        if c in text and re.search(r"(?<![a-z0-9_\-])" + re.escape(c) + r"(?![a-z0-9_\-])", text):
            return True
    return False


class Talk:
    """State of one history file: the current turn, what was said, and the uses found.

    Prompt kinds: human; system (automation, schedule); agent (brief to a helper agent);
    program (non-interactive run: a person or a script, the record does not say).
    """

    def __init__(self, conv):
        self.conv = conv
        self.turn = None
        self.kind = None
        self.text = ""
        self.injected = []
        self.pending = []
        self.uses = []
        self.days = {}

    def seen(self, ts):
        if ts is None:
            return
        d = local_day(ts)
        v = self.days.get(d)
        if v is None:
            self.days[d] = [ts, ts]
        else:
            v[0], v[1] = min(v[0], ts), max(v[1], ts)

    def prompt(self, key, kind, text):
        if kind in ("human", "program"):
            sig = 1 if CORRECTION.search(text[:300]) else 0  # a long brief is not a reaction
            if kind == "human":
                for u in self.pending:
                    u["a"] = sig
            self.pending = []
        self.turn, self.kind, self.text, self.injected = key, kind, text, []

    def inject(self, text):
        if text:
            self.injected.append(text[:60000])

    def who(self, name) -> str:
        if self.kind is None:
            return "unknown"
        if mentions(name, self.text):
            if self.kind == "human":
                return "user"
            if self.kind == "system":
                return "system"
            if self.kind == "program":
                return "unknown"
        if any(mentions(name, t) for t in self.injected):
            return "system"
        return "agent"

    def use(self, name, ts, uid, plugin=None, sure=True, slash=False, by=None):
        u = {"n": name, "p": plugin, "t": ts, "i": h(uid), "k": h(self.turn if self.turn is not None else self.conv),
             "c": h(self.conv), "b": by or self.who(name), "a": None}
        if not sure:
            u["m"] = 1
        if slash:
            u["s"] = 1
        self.uses.append(u)
        self.pending.append(u)
        return u

    def result(self) -> dict:
        return {"d": self.days, "u": self.uses}


# ---------------------------------------------------------------- installed skills
def skill_entry(skill_md: Path, name: str, place: str, plugin=None, **extra):
    try:
        raw = skill_md.read_bytes()
        mtime = skill_md.stat().st_mtime
    except OSError:
        return None
    text = raw.decode("utf-8-sig", "replace").replace("\r\n", "\n")
    fm = front_matter(text)
    meta = fm.get("metadata") if isinstance(fm.get("metadata"), dict) else {}
    desc = fm.get("description")
    e = {"name": name, "alias": fm.get("name") if isinstance(fm.get("name"), str) else None, "plugin": plugin,
         "kind": "skill", "place": place, "status": "installed", "file": skill_md, "fm": fm, "meta": meta,
         "version": str(fm.get("version") or meta.get("version") or "") or None,
         "updated": local_day(mtime), "hash": hashlib.sha1(text.encode("utf-8", "surrogatepass")).hexdigest()[:10],
         "description": desc.strip() if isinstance(desc, str) else ""}
    e.update(extra)
    return e


def skills_in(folder: Path, place: str, plugin=None, **extra) -> list:
    out = []
    for d in subdirs(folder):
        e = skill_entry(d / "SKILL.md", d.name, place, plugin, **extra)
        if e:
            out.append(e)
    return out


def version_key(name: str):
    return [(1, int(x), "") if x.isdigit() else (0, 0, x) for x in re.findall(r"\d+|[a-z]+", name.lower())]


def newest_version(folder: Path):
    ds = [d for d in subdirs(folder) if re.match(r"v?\d", d.name)] or subdirs(folder)
    return max(ds, key=lambda d: version_key(d.name)) if ds else None


def author_name(manifest: dict):
    a = (manifest or {}).get("author")
    if isinstance(a, dict):
        a = a.get("name")
    return re.sub(r"\s*<[^>]*>", "", a).strip() or None if isinstance(a, str) else None


def file_sig(path):
    st = os.stat(path)
    return [st.st_size, st.st_mtime_ns]
