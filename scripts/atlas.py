"""Build an offline skill guide and annual rankings. / スキル図鑑と年間ランキングを作る。"""
import argparse
import hashlib
import re
import datetime
import json
from pathlib import Path
import sys
import tempfile

if sys.version_info < (3, 11):
    raise SystemExit("Python 3.11 or newer is needed (3.14 recommended). This is %d.%d. / Python 3.11以上が必要です"
                     "（3.14を推奨）。今のPythonは%d.%dです。\nWindows: py --list" % (sys.version_info[:2] * 2))
import collect

ROOT = Path(__file__).resolve().parents[1]
NAMES = {"codex": "Codex", "claude": "Claude Code", "agy": "AGY"}


def check_read(agents, quiet):
    """Say why files were skipped. Stop when every one was refused, so that an empty report never looks real."""
    refused = read = 0
    for a in agents:
        why = {u["reason"]: u["count"] for u in a["coverage"]["unreadable"]}
        read += a["coverage"]["files_read"]
        refused += why.get("open_failed", 0)
        for reason, text in [("open_failed", "history files could not be opened / 開けなかった履歴ファイル"),
                             ("zstd_missing", "history files are compressed. Use Python 3.14. / "
                                              "圧縮された履歴ファイル。Python 3.14で読めます。"),
                             ("unsupported_format", "conversations are in an unsupported format / 未対応の形式の会話")]:
            if why.get(reason) and not quiet:
                print("  %s: %d %s" % (NAMES[a["id"]], why[reason], text))
    if refused and not read:
        raise SystemExit("No report was made: none of the history files could be opened. If an AI agent ran this in a "
                         "sandbox, ask the user for permission and run it outside the sandbox.\n"
                         "履歴ファイルを1件も開けなかったため、図鑑を作りませんでした。AIがサンドボックス（制限された環境）の中で"
                         "実行した場合は、利用者の許可を得て、その外で実行してください。")


def validate(data):
    if data["demo"]:
        digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        if digest != "80994642f2c2494fe7ba50525edac0ef774c72d087ce0ea04e5b56650eda5b8b":
            raise ValueError("Unreviewed sample data / デモ用の見本と一致しません")
    agents = {"codex", "claude", "agy"}
    for name, pair in data.get("coverage", {}).items():
        if name not in agents or len(pair) != 2 or any(type(v) is not int or v < 0 for v in pair):
            raise ValueError("Invalid file counts / 履歴ファイル数が不正です")
    for row in data["rows"]:
        n = row["count"]
        if row["agent"] not in agents or (n is not None and (type(n) is not int or n < 0)):
            raise ValueError("Invalid usage record / 利用記録が不正です")


def generate(data):
    validate(data)
    def read(name):
        return (ROOT / "assets" / name).read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    parts = {"THEME": read("atlas-diagrams.css"), "DRAW": read("atlas-diagrams.js"), "ROWS": payload,
             "LABCSS": read("insights.css"), "LABJS": read("insights.js")}
    return re.sub(r"/\*(THEME|DRAW|ROWS|LABCSS|LABJS)\*/", lambda m: parts[m[1]], read("page.html"))


def scan(home, year, own, agents="claude,codex,agy", quiet=False, *, private=None):
    home = home.resolve()
    private = private or ROOT / "private"
    private.mkdir(mode=0o700, parents=True, exist_ok=True)
    cache_dir = private / "cache" / collect.C.h(home)
    with tempfile.TemporaryDirectory(dir=private, prefix="atlas-") as folder:
        rc = collect.main(["--home", str(home.resolve()), "--out", folder,
                           "--from", f"{year}-01-01", "--to", f"{year}-12-31",
                           "--agents", agents] + (["--quiet"] if quiet else []), cache_dir=cache_dir)
        if rc:
            raise SystemExit(rc)
        result = json.loads((Path(folder) / "collected.json").read_text(encoding="utf-8"))
    check_read(result["agents"], quiet)
    rows = []
    for s in result["skills"]:
        if s["kind"] != "skill":
            continue
        name = s["name"]
        usage = s.get("uses") or {}
        rows.append(dict(id=s["id"], version=s.get("version"), fingerprint=s.get("hash"),
                         plugin=s.get("plugin"), similar=s["similar"], listing=s["listing"],
                         same_name=s["same_name"], peers=[p["name"] for p in s["with"]],
                         by=usage.get("by") if usage.get("total") else None,
                         after=usage.get("after") if usage.get("total") else None,
                         name=name, agent=s["agent"], origin="own" if name in own else s["origin"],
                         inferred=name not in own and s.get("origin_reason") == "user_install_inferred",
                         desc=(s.get("description") or "")[:500], gone=s["status"] == "gone",
                         project=s["place"] == "project",
                         count=(s["uses"] or {}).get("total") or None))
    coverage = {a["id"]: [a["coverage"][k] for k in ("files_read", "files_seen")]
                for a in result["agents"]}
    return dict(rows=rows, year=year, demo=False, coverage=coverage)


def compare_inventory(data, cache):
    """Compare installed copies only, independently for each selected agent."""
    data.update(changes=[], baselines=[])
    snapshots = {}
    for agent in data["coverage"]:
        path = cache / (agent + "-inventory.json")
        current = {r["id"]: [r["name"], r["version"], r["fingerprint"]]
                   for r in data["rows"] if r["agent"] == agent and not r["gone"]}
        snapshots[path] = current
        previous = collect.C.read_json(path)
        if not isinstance(previous, dict) or not all(
                isinstance(v, list) and len(v) == 3 for v in previous.values()):
            continue
        data["baselines"].append(agent)
        for key in sorted(previous.keys() | current.keys()):
            if current.get(key) == previous.get(key):
                continue
            kind = "missing" if key not in current else "added" if key not in previous else "changed"
            data["changes"].append(dict(agent=agent, name=(current.get(key) or previous[key])[0], kind=kind))
    return snapshots


def top(data, n=5):
    """The first lines of each ranking, so that an AI agent can answer without opening the page."""
    lines = ["Requests that used each skill, by agent | スキルを使った依頼数（AI別の上位）"]
    for agent in data["coverage"]:
        used = sorted((r for r in data["rows"] if r["agent"] == agent and r["count"]),
                      key=lambda r: (-r["count"], r["name"]))
        lines.append("  %s: %s" % (NAMES[agent], ", ".join("%s %d" % (r["name"], r["count"]) for r in used[:n])
                                   or "no record / 記録なし"))
    return lines


def main():
    for stream in (sys.stdout, sys.stderr):  # a Windows code page may lack some of the characters
        stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, default=datetime.date.today().year)
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--own", action="append", default=[], help="Your skill name / 自作スキル名")
    parser.add_argument("--agents", default="claude,codex,agy",
                        help="Comma-separated agents / 対象AIをカンマ区切りで指定 (agy,claude,codex)")
    parser.add_argument("--quiet", action="store_true", help="Hide progress / 進捗を非表示")
    args = parser.parse_args()
    if args.demo:
        data = json.loads((ROOT / "assets/sample.json").read_text(encoding="utf-8"))
        if data.get("demo") is not True:
            raise ValueError("Demo only / 公開先には見本のみ出力できます")
        out = ROOT / "docs/index.html"
    else:
        if not 2000 <= args.year <= datetime.date.today().year:
            parser.error("Choose a year from 2000 through this year. / 2000年から今年までを指定してください。")
        agents = list(dict.fromkeys(a.strip() for a in args.agents.split(",") if a.strip()))
        if not agents or not set(agents) <= set(collect.ADAPTERS):
            parser.error("--agents: choose agy, claude or codex / agy, claude, codex から指定")
        data = scan(args.home, args.year, args.own, ",".join(agents), args.quiet)
        suffix = "" if len(agents) == len(collect.ADAPTERS) else "-" + "-".join(sorted(agents))
        out = ROOT / "private" / f"atlas-{args.year}{suffix}.html"
    out.parent.mkdir(exist_ok=True)
    if args.demo:
        out.write_bytes(generate(data).encode("utf-8"))
    else:
        snapshots = compare_inventory(data, ROOT / "private" / "cache" / collect.C.h(args.home.resolve()))
        collect.write_atomic(out, generate(data))
        for path, snapshot in snapshots.items():
            collect.write_atomic(path, json.dumps(snapshot, ensure_ascii=False))
        if not args.quiet:
            print("\n".join(top(data)))
    print("Open in your browser / ブラウザーで開く", out)


if __name__ == "__main__":
    main()

