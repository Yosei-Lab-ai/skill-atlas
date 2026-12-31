"""Build an offline skill guide and annual rankings. / スキル図鑑と年間ランキングを作る。"""
import argparse
import hashlib
import re
import datetime
import json
from pathlib import Path
import tempfile
import collect

ROOT = Path(__file__).resolve().parents[1]


def validate(data):
    if data["demo"]:
        digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        if digest != "f2c90d73e6143effb9a6697525dba366dbca2d7214b38f1e7e1ebc90a3b4b8da":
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
    parts = {"THEME": read("atlas-diagrams.css"), "DRAW": read("atlas-diagrams.js"), "ROWS": payload}
    return re.sub(r"/\*(THEME|DRAW|ROWS)\*/", lambda m: parts[m[1]], read("page.html"))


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
    rows = []
    for s in result["skills"]:
        if s["kind"] != "skill":
            continue
        name = s["name"]
        rows.append(dict(name=name, agent=s["agent"], origin="own" if name in own else s["origin"],
                         inferred=name not in own and s.get("origin_reason") == "user_install_inferred",
                         desc=(s.get("description") or "")[:500], gone=s["status"] == "gone",
                         project=s["place"] == "project",
                         count=(s["uses"] or {}).get("total") or None))
    coverage = {a["id"]: [a["coverage"][k] for k in ("files_read", "files_seen")]
                for a in result["agents"]}
    return dict(rows=rows, year=year, demo=False, coverage=coverage)


def main():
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
        collect.write_atomic(out, generate(data))
    print("Open in your browser / ブラウザーで開く", out)


if __name__ == "__main__":
    main()

