---
name: skill-atlas
description: Build an offline guide to installed AI skills and rank them by annual request counts. AIスキルの図鑑と年間の依頼数ランキングを端末内で作成します。
---

# Skill Atlas | スキル図鑑

Keep this folder intact. Use this skill when a user asks to explore their installed skills or review which skills they used most in a year.

このフォルダーの構成を保ちます。利用者が手持ちのスキルや、ある年によく使ったスキルを知りたいときに使います。

1. For a demo, open `docs/index.html`. For a personal report, explain which local logs are read and use the user's authorized scope.
   - デモは `docs/index.html` を開きます。個人版は読み取る履歴を説明し、利用者が許可した範囲で実行します。
2. Resolve the absolute directory of **this loaded SKILL.md** as `SKILL_DIR`. Run `python3 "<SKILL_DIR>/scripts/atlas.py"` or on Windows `py -3 "<SKILL_DIR>\scripts\atlas.py"`, replacing the placeholder with the actual directory. Never resolve it against the user's working directory. For the demo, resolve `docs/index.html` the same way. Append `--year YYYY` or `--agents agy`, `--agents claude`, `--agents codex` as requested. Multiple agents take comma-separated IDs. Keep progress visible unless asked otherwise.
   - 読み込んだ **この SKILL.md と同じフォルダー** の絶対パスを `<SKILL_DIR>` に入れ、その中の `scripts/atlas.py` を実行します。作業中のワークスペースを基準にしません。見本の `docs/index.html` も同じ基準です。対象年は `--year YYYY`、対象AIは `--agents agy` などで指定し、複数ならカンマで区切ります。通常は進捗を表示します。
3. Give the user the local report path. Explain missing records and the per-agent counting rules in README.md. Keep logs and reports on the device.
   - 出力したHTMLの場所、記録の欠落、AIごとの数え方を伝えます。履歴とレポートは端末外に送信しません。

