---
name: skill-atlas
description: Build an offline guide to installed AI skills and rank them by annual request counts. AIスキルの図鑑と年間の依頼数ランキングを端末内で作成します。
---

# Skill Atlas | スキル図鑑

Keep this folder intact. Use this skill when a user asks to explore their installed skills or review which skills they used most in a year.

このフォルダーの構成を保ちます。利用者が手持ちのスキルや、ある年によく使ったスキルを知りたいときに使います。

1. For a demo, open `docs/index.html`. For a personal report, explain which local logs are read and use the user's authorized scope.
   - デモは `docs/index.html` を開きます。個人版は読み取る履歴を説明し、利用者が許可した範囲で実行します。
2. From this folder run `python3 scripts/atlas.py` (Windows: `py -3 scripts/atlas.py`). Append `--year YYYY` if requested.
   - このフォルダーで上記を実行します。年の指定があれば引数に加えます。
3. Give the user the local report path. Explain missing records and the per-agent counting rules in README.md. Keep logs and reports on the device.
   - 出力したHTMLの場所、記録の欠落、AIごとの数え方を伝えます。履歴とレポートは端末外に送信しません。

