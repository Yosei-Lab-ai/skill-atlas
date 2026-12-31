---
name: skill-atlas
description: Build an offline guide to installed AI skills and rank them by annual request counts, compare similar skills and diagnose unexpected results. AIスキルの図鑑と年間の依頼数ランキングを端末内で作成し、類似スキルの比較や原因の切り分けを支援します。
---

# Skill Atlas | スキル図鑑

Keep this folder intact. Use this skill when a user asks to explore their installed skills or review which skills they used most in a year.

このフォルダーの構成を保ちます。利用者が手持ちのスキルや、ある年によく使ったスキルを知りたいときに使います。

1. If the user only shared the link, or asked what this is or to look at it, say in a few lines what it does, give the demo https://yosei-lab-ai.github.io/skill-atlas/ and ask one question: may you read the AI history on this device (`~/.codex`, `~/.agents/skills`, `~/.claude`, `~/.gemini`, plus Git settings to tell who made a skill) and build their own guide? If they already asked for their own guide or ranking, go to step 2.
   - リンクだけを渡された時や、「これは何？」「読み込んで見て」と言われた時は、何ができるかを数行で伝え、上のデモを案内します。続けて「この端末にあるAIの履歴と、スキルの作者を見分けるためのGit設定を読んで、ご自身の図鑑を作ってよいですか」と1回だけ聞きます。自分の図鑑やランキングを頼まれている時は、2へ進みます。
2. Resolve the absolute directory of **this loaded SKILL.md** as `SKILL_DIR`. Run `python3 "<SKILL_DIR>/scripts/atlas.py"` or on Windows `py -3 "<SKILL_DIR>\scripts\atlas.py"`, replacing the placeholder with the actual directory. Never resolve it against the user's working directory. For the demo, resolve `docs/index.html` the same way. Append `--year YYYY` or `--agents agy`, `--agents claude`, `--agents codex` as requested. Multiple agents take comma-separated IDs. Keep progress visible unless asked otherwise. If you only have the link, first get the whole folder (`git clone https://github.com/Yosei-Lab-ai/skill-atlas`, or the ZIP in README.md). Python 3.11 or newer is needed. The first run can take a few minutes, so allow at least 10 minutes before a timeout.
   - 読み込んだ **この SKILL.md と同じフォルダー** の絶対パスを `<SKILL_DIR>` に入れ、その中の `scripts/atlas.py` を実行します。作業中のワークスペースを基準にしません。見本の `docs/index.html` も同じ基準です。対象年は `--year YYYY`、対象AIは `--agents agy` などで指定し、複数ならカンマで区切ります。通常は進捗を表示します。リンクだけがある時は、先にフォルダー全体を取得します。Python 3.11以上が必要です。初回は数分かかることがあるため、制限時間は10分以上にします。
3. If it says that history files could not be opened, a sandbox is probably blocking them. Ask the user before running it outside the sandbox. Do not present an empty report as the result.
   - 履歴ファイルを開けないと表示された時は、サンドボックス（制限された環境）が止めている可能性があります。その外で実行する前に、利用者の許可を得ます。空の図鑑を結果として渡しません。
4. Give the user the local report path and list the top skills for each agent. Explain missing records and the per-agent counting rules in README.md. Keep logs and reports on the device.
   - 出力したHTMLの場所とAIごとの上位のスキル、記録の欠落、AIごとの数え方を伝えます。履歴とレポートは端末外に送信しません。
5. For comparison, use the chosen agent's record and explain the limits of the evidence. For diagnosis, distinguish L1 observations from L2 hypotheses. L3 opens a manual worksheet only. Never treat it as permission to call an AI, spend money, upload answers or change a skill.
   - 比較では選択したAIの記録を使い、計測上の制約を伝えます。診断ではL1の観測とL2の仮説を分けます。L3の承認は比較表を開くためだけです。AI実行、課金、回答の送信、スキル変更の承認には使いません。

