"""Build an offline skill guide and annual rankings. / スキル図鑑と年間ランキングを作る。"""
import argparse
import datetime
import json
from pathlib import Path
import tempfile
import collect

ROOT = Path(__file__).resolve().parents[1]


def generate(data):
    def read(name):
        return (ROOT / "assets" / name).read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return (read("page.html").replace("/*THEME*/", read("atlas-diagrams.css"))
            .replace("/*DRAW*/", read("atlas-diagrams.js")).replace("/*ROWS*/", payload))


def scan(home, year, own):
    with tempfile.TemporaryDirectory(prefix="atlas-") as folder:
        rc = collect.main(["--home", str(home.resolve()), "--out", folder,
                           "--from", f"{year}-01-01", "--to", f"{year}-12-31", "--quiet"])
        if rc:
            raise SystemExit(rc)
        result = json.loads((Path(folder) / "collected.json").read_text(encoding="utf-8"))
    rows = []
    for s in result["skills"]:
        if s["kind"] != "skill":
            continue
        name = s["name"]
        rows.append(dict(name=name, agent=s["agent"], origin="own" if name in own else s["origin"],
                         desc=s["description"][:500], gone=s["status"] == "gone",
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
    args = parser.parse_args()
    if args.demo:
        data = json.loads((ROOT / "assets/sample.json").read_text(encoding="utf-8"))
        out = ROOT / "docs/index.html"
    else:
        if not 2000 <= args.year <= datetime.date.today().year:
            parser.error("Choose a year from 2000 through this year. / 2000年から今年までを指定してください。")
        data = scan(args.home, args.year, args.own)
        out = ROOT / "private" / f"atlas-{args.year}.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(generate(data), encoding="utf-8")
    print("Open in your browser / ブラウザーで開く", out)


if __name__ == "__main__":
    main()

