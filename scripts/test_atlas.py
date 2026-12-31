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
    assert scan(home, 2026, [])["rows"] == []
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
    data = scan(home, 2026, ["alpha"])
    counts = {r["agent"]: r["count"] for r in data["rows"] if r["name"] == "alpha"}
    assert counts["codex"] == 2, counts
    assert counts["claude"] is None, counts
    assert not any(r["count"] for r in scan(home, 2025, [])["rows"])
    assert "private-phrase" not in generate(data)
    data["rows"][0]["desc"] = "</script><script>bad()"
    assert "</script><script>bad()" not in generate(data)
print("Atlas tests passed / 集計とデモの検証に合格")

