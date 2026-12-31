# Skill Atlas | スキル図鑑

Explore your AI skills and see which ones you used most this year. Open a card for an animated diagram, a short description and the request count for each agent.

今年よく使ったAIスキルを振り返れます。カードを開くと、動く図解、スキルの説明、AIごとの依頼数が見られます。

**[Try the interactive demo / デモを試す](https://yosei-lab-ai.github.io/skill-atlas/)** · [Download ZIP / ダウンロード](https://github.com/Yosei-Lab-ai/skill-atlas/archive/refs/heads/main.zip)

The demo uses eight fictional skills and sample counts. It cannot read your local files. Select **Most used** to see the rankings. Switch between Codex, Claude Code and AGY (Antigravity), or view all three together.

デモの8種類のスキルと件数は架空です。デモは端末の履歴を読みません。「よく使った順」で、Codex・Claude Code・AGY（Antigravity）の統合ランキングとAI別のランキングを切り替えられます。

## Compare and diagnose / 比較と診断ラボ

Open a card, choose the agent, then select **Compare** or **Diagnose**. The two tabs count individual skill copies, so their totals can exceed the guide's grouped count.

カードから対象AIの「比較する」「診断する」を選べます。比較と診断では同名でもAIごとの記録を分けるため、図鑑より件数が多くなる場合があります。

- **Compare** checks versions and text fingerprints across agents. The first scan saves a local inventory per agent. Later scans show additions, changes and missing entries. Missing does not mean deleted. Versions describe the current installation, including when viewing a past year.
  - **比較**ではAIごとの同名スキルの版番号と手順書の本文を照合します。初回に配置一覧を端末内に保存し、次回から新着・変更・未検出を表示します。未検出でも削除されたとは限りません。過去の年を指定しても、版は現在の配置を使います。
- **Blind A/B** suggests up to three similar descriptions per agent. Paste answers to the same request, shuffle and pick one. The demo has sample answers for Meeting notes and Weekly brief. Reloading clears drafts and preferences.
  - **匿名比較**では同じAI内の説明文が近い候補を最大3件提示します。同じ依頼への回答を貼り付け、順序を混ぜて選ぶとスキル名が分かります。デモでは議事録作成と週報作成の架空の回答を試せます。再読み込みで入力と選択は消えます。
- **Lab** separates recorded evidence (L1), ranked hypotheses from 11 causes (L2) and an opt-in worksheet for a single-variable comparison (L3). No API calls, skill edits or deletions. Results are cleared when you leave or change the plan.
  - **診断ラボ**ではL1で記録を確認し、L2で11原因のうち上位3候補と改善案を読み、L3で承認後に1条件だけ変えた結果を記入します。外部AIの実行、スキルの変更・削除は行いません。条件変更や移動で実験欄は消えます。

Trigger source is inferred. A correction signal means a correction phrase occurred in the first 300 characters of a follow-up user message. It is not a failure rate. The latest observed Claude Code list can show full or shortened descriptions, or an absent skill. Unknown coverage remains unmeasured.

発動元は推定です。是正シグナルは、確認できた次の本人入力の冒頭300文字に訂正語があった件数です。失敗率ではありません。Claude Codeで最後に観測できた一覧では、全文提示・途中省略・未提示を区別します。記録がないものは未計測です。

## Install as a skill / スキルとして導入する

Extract a fresh ZIP. Copy the entire extracted folder to **one** location below and name it `skill-atlas`. The file at the destination must be `skill-atlas/SKILL.md`, with `scripts/` and `assets/` beside it. Skip any existing `private/` folder when copying. Start a new session and ask “Use skill-atlas to show my AGY skills for this year.”

新しく展開したZIPのフォルダーを、利用するAIに合わせて下のいずれかに置きます。フォルダー名は `skill-atlas` とし、その直下に `SKILL.md`、`scripts/`、`assets/` が並ぶようにします。以前の `private/` はコピーしません。新しいセッションで「skill-atlas で今年のAGYのスキル図鑑を作って」と依頼します。

| Agent / AI | Personal installation / 個人用の配置先 |
| --- | --- |
| [AGY](https://antigravity.google/docs/customization-discovery/?tab=cli) | `~/.gemini/config/skills/skill-atlas/` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `~/.claude/skills/skill-atlas/` |
| [Codex](https://developers.openai.com/codex/skills/) | `~/.agents/skills/skill-atlas/` |

`~` means your home folder. On Windows use `%USERPROFILE%` in Explorer. The assistant running the skill and the agents whose history is counted are independent.

`~` はホームフォルダーです。Windowsのエクスプローラーでは `%USERPROFILE%` を使います。スキルを実行するAIと、履歴を集計するAIは別々に選べます。

## Make your own guide / 自分の図鑑を作る

**Ask your AI.** Paste this into Claude Code, Codex or AGY. It reads the AI history on your device and takes a few minutes.

**AIに頼む場合**は、次の文をClaude Code、Codex、AGYのどれかに貼り付けます。端末にあるAIの履歴を読み、数分で作ります。

```text
https://github.com/Yosei-Lab-ai/skill-atlas
Read SKILL.md, then make my own skill guide from the AI history on this device.
SKILL.mdを読んで、この端末にあるAIの履歴から私のスキル図鑑を作ってください。
```

**Do it yourself / 自分で実行する場合**

Download and extract the ZIP. In the extracted folder, run the command below with Python 3.11 or newer. Python 3.14 is recommended for compressed history. No API key or package installation is needed.

ZIPを展開し、展開したフォルダーで下のコマンドを実行します。Python 3.11以上が必要です。圧縮履歴を読む場合は3.14を推奨します。APIキーや追加パッケージは不要です。

```sh
python3 scripts/atlas.py
```

On Windows / Windowsの場合

```powershell
py -3 scripts/atlas.py
```

Open the HTML file printed by the command in a browser. Run again to refresh it. By default the report uses the current calendar year. To select a year and mark a skill you wrote, use:

表示されたHTMLファイルをブラウザーで開きます。更新するときは再実行します。標準では今年の履歴を集計します。年と自作スキル名を指定する例です。

```sh
python3 scripts/atlas.py --year 2026 --own my-skill
```

For a quick AGY-only check, run `python3 scripts/atlas.py --agents agy` (Windows: `py -3 scripts/atlas.py --agents agy`). Use `--agents claude,codex` for two agents or omit the flag for all three. Subset reports get a separate filename. Progress and the five most used skills per agent are shown by default. Use `--quiet` to print just the report path.

AGYだけ試すには、上のコマンドに `--agents agy` を付けます。2つなら `--agents claude,codex`、指定なしなら3つすべてを集計します。対象を絞ったレポートは別名で保存します。通常は進捗とAIごとの上位5件を表示し、`--quiet` を付けると出力先だけを表示します。

The first run reads the selected history. Subsequent runs reuse per-agent records in `private/cache/` when file size, modification time and reader version match. This cache includes skill names and activity times. Keep it local. Removing only this cache forces a fresh scan on the next run.

初回は指定したAIの履歴を読みます。次回からは、サイズ、更新日時、読み取り処理の版が同じ履歴の集計用データを `private/cache/` から再利用します。スキル名や利用日時を含むため、端末外に共有しないでください。このキャッシュだけを削除すると次回は再集計します。

AGY user skills with no stronger source evidence appear as **Mine (inferred)**. A manually installed third-party skill can also match. Use `--own NAME` to mark your own skill explicitly. A skill missing from global discovery may belong to a project.

AGYの手元追加分に作者や配布元の根拠がない場合は「自作（推定）」と表示します。手動で追加した他者のスキルも該当し得ます。自作と明示する場合は `--own スキル名` を指定します。グローバル一覧で見つからないスキルには、プロジェクト固有のものも含まれます。

## What the numbers mean / 数字の読み方

- Codex and AGY count requests with a recorded read of a skill’s instructions. Claude Code uses recorded skill calls. Repeated reads of the same skill during one request count once. A read does not prove the task succeeded.
  - CodexとAGYは、AIがスキルの手順書を読み込んだ依頼を数えます。Claude Codeはスキルの呼び出し記録を使います。1つの依頼で同じ手順書を何度読んでも1件です。作業の成功を示す数字ではありません。
- The combined view groups skills by name, even across different versions. One request sent to two agents counts twice. A request involving several skills counts once for each skill.
  - 統合表示では版が異なっても同じ名前をまとめます。2つのAIに依頼すると2件です。複数のスキルを使った場合は各スキルに1件ずつ加算します。
- Missing, unsupported or compressed logs can leave gaps. A dash means no usable record. Open **How requests are counted** to check file coverage. Built-in commands are excluded from this release.
  - 履歴の削除、未対応の形式、圧縮などで集計が欠ける場合があります。「—」は記録なしです。「依頼数の数え方」で読み取れたファイル数を確認できます。この版では組み込みコマンドを除いています。

## Privacy / プライバシー

The local generator reads agent settings, skill metadata and history under `~/.codex`, `~/.agents/skills`, `~/.claude` and `~/.gemini`. To tell who made a skill, it also compares the name and email in `~/.gitconfig` and the Git settings of folders that hold skills. The report does not include that name or email. It processes these locally. Reports include skill names, descriptions in their original language and usage statistics. Diagrams are suggestions based on keywords. Keep the generated `private/` folder to yourself.

端末内の上記フォルダーからAIの設定、スキル情報、履歴を読み、端末内で集計します。スキルの作者を見分けるため、`~/.gitconfig` の名前とメールアドレス、スキルがあるフォルダーのGit設定も照合に使います。この名前とメールアドレスはレポートに載せません。個人用レポートにはスキル名、原文の説明、利用統計が含まれます。図解はキーワードから推定します。生成された `private/` フォルダーは公開しないでください。

## Development / 開発

Rebuild the fictional demo and run offline tests / 架空データのデモを再生成し、オフラインで検証する

```sh
python3 scripts/atlas.py --demo
python3 scripts/test_atlas.py
```

Optional UI checks use Playwright with Chromium and WebKit: `python3 scripts/test_insights.py`.
追加の画面テストはPlaywrightのChromiumとWebKitで実行します。

[MIT License / MITライセンス](LICENSE) · 妖精商会

