"""Offline acceptance test / 架空の記録で集計と公開デモを検証する。"""
from pathlib import Path
import tempfile
import json
from atlas import generate, scan, ROOT

sample = json.loads((ROOT / "assets/sample.json").read_text(encoding="utf-8"))
assert sample["demo"] is True
assert generate(sample) == (ROOT / "docs/index.html").read_text(encoding="utf-8")
assert {r["agent"] for r in sample["rows"]} == {"codex", "claude", "agy"}
assert sum(r["count"] for r in sample["rows"] if r["name"] == "Meeting notes") == 91
assert all(r["count"] is None for r in sample["rows"] if r["name"] == "Travel list")
for invalid in [dict(sample, extra=True), dict(sample, demo=False, coverage={"agy": [1,"2"]}),
                dict(sample, demo=False, rows=[dict(sample["rows"][0], count="1")])]:
    try:
        generate(invalid)
    except ValueError:
        pass
    else:
        raise AssertionError("Unexpected data accepted")
with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)
    def run(year, own, agents="claude,codex,agy"):
        return scan(home, year, own, agents, quiet=True, private=home / "private")
    assert run(2026, [])["rows"] == []
    shared = home / ".agents/skills/first-run"
    shared.mkdir(parents=True)
    (shared / "SKILL.md").write_text("---\nname: first-run\ndescription: Check data\n---\n", encoding="utf-8")
    assert [r["name"] for r in run(2026, [], "codex")["rows"]] == ["first-run"]
    for root in [".codex", ".claude", ".gemini"]:
        folder = home / root / "skills" / "alpha"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\nname: alpha\ndescription: Make charts\n---\n", encoding="utf-8")
    log = home / ".codex/sessions/2026/05/01/rollout-2026-05-01T10-00-00-demo.jsonl"
    log.parent.mkdir(parents=True)
    entries = []
    def emit(kind, **payload):
        entries.append(json.dumps(dict(timestamp="2026-05-01T09:00:00Z",
                                       ordinal=len(entries), type=kind, payload=payload)))
    emit("session_meta", id="demo", source="cli", thread_source="user")
    for turn in ["a", "b"]:
        emit("event_msg", type="item_completed", turn_id=turn,
             item=dict(type="UserMessage", id=turn, content=[dict(type="text", text="private-phrase")]))
        for i in range(2):
            emit("response_item", type="function_call", name="shell_command", call_id=turn+str(i),
                 arguments=json.dumps({"command": "cat ~/.codex/skills/alpha/SKILL.md"}))
    log.write_text("\n".join(entries)+"\n", encoding="utf-8")
    data = run(2026, ["alpha"])
    counts = {r["agent"]: r["count"] for r in data["rows"] if r["name"] == "alpha"}
    assert counts["codex"] == 2, counts
    assert counts["claude"] is None, counts
    assert not any(r["count"] for r in run(2025, [])["rows"])
    assert "private-phrase" not in generate(data)
    data["rows"][0]["desc"] = "</script><script>bad()"
    assert "</script><script>bad()" not in generate(data)
    assert counts["agy"] is None, counts
    config = home / ".gemini/config"
    config.mkdir(parents=True)
    def add_skill(path, author=""):
        path.mkdir(parents=True)
        content = f"---\nname: {path.name}\ndescription: Split tasks\n{author}---\n"
        (path / "SKILL.md").write_text(content, encoding="utf-8")
    add_skill(home / "extras/splitter")
    add_skill(config / "skills/vendor", "author: Example Studio\n")
    add_skill(config / "skills/builtin-test", "author: Google\n")
    (config / "skills.json").write_text(json.dumps({"entries": [{"path": "../../extras/splitter"}]}), encoding="utf-8")
    agy = run(2026, [], "agy")
    assert list(agy["coverage"]) == ["agy"]
    by_name = {r["name"]: r for r in agy["rows"]}
    for name in ["alpha", "splitter"]:
        assert by_name[name]["origin"] == "own" and by_name[name]["inferred"], by_name
    assert by_name["vendor"]["origin"] == "other"
    assert by_name["builtin-test"]["origin"] == "official"
    from unittest.mock import patch
    from adapters import codex, claude
    with patch.object(codex, "sources", side_effect=AssertionError), patch.object(claude, "sources", side_effect=AssertionError):
        assert run(2026, [], "agy") == agy
    with patch.object(codex, "parse", side_effect=AssertionError):
        assert run(2026, ["alpha"], "codex")["coverage"]["codex"] == [1, 1]
    emit("event_msg", type="item_completed", turn_id="c",
         item=dict(type="UserMessage", id="c", content=[dict(type="text", text="test")]))
    emit("response_item", type="function_call", name="shell_command", call_id="c0",
         arguments=json.dumps({"command": "cat ~/.codex/skills/alpha/SKILL.md"}))
    log.write_text("\n".join(entries)+"\n", encoding="utf-8")
    fresh = run(2026, [], "codex")
    assert sum(r["count"] or 0 for r in fresh["rows"]) == 3
    cache = next((home / "private/cache").glob("*/codex.json"))
    assert "private-phrase" not in cache.read_text(encoding="utf-8")
    assert run(2026, [], "codex") == fresh
    assert not list((home / "private").glob("*/collected.json"))
print("Atlas tests passed / 集計とデモの検証に合格")

