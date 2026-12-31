# Skill Atlas | スキル図鑑

Explore your AI skills and see which ones you used most this year. Open a card for an animated diagram, a short description and the request count for each agent.

今年よく使ったAIスキルを振り返れます。カードを開くと、動く図解、スキルの説明、AIごとの依頼数が見られます。

**[Try the interactive demo / デモを試す](https://yosei-lab-ai.github.io/skill-atlas/)** · [Download ZIP / ダウンロード](https://github.com/Yosei-Lab-ai/skill-atlas/archive/refs/heads/main.zip)

The demo uses eight fictional skills and sample counts. It cannot read your local files. Select **Most used** to see the rankings. Switch between Codex, Claude Code and AGY (Antigravity), or view all three together.

デモの8種類のスキルと件数は架空です。デモは端末の履歴を読みません。「よく使った順」で、Codex・Claude Code・AGY（Antigravity）の統合ランキングとAI別のランキングを切り替えられます。

## Make your own guide / 自分の図鑑を作る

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

## What the numbers mean / 数字の読み方

- Codex and AGY count requests with a recorded read of a skill’s instructions. Claude Code uses recorded skill calls. Repeated reads of the same skill during one request count once. A read does not prove the task succeeded.
  - CodexとAGYは、AIがスキルの手順書を読み込んだ依頼を数えます。Claude Codeはスキルの呼び出し記録を使います。1つの依頼で同じ手順書を何度読んでも1件です。作業の成功を示す数字ではありません。
- The combined view groups skills by name, even across different versions. One request sent to two agents counts twice. A request involving several skills counts once for each skill.
  - 統合表示では版が異なっても同じ名前をまとめます。2つのAIに依頼すると2件です。複数のスキルを使った場合は各スキルに1件ずつ加算します。
- Missing, unsupported or compressed logs can leave gaps. A dash means no usable record. Open **How requests are counted** to check file coverage. Built-in commands are excluded from this release.
  - 履歴の削除、未対応の形式、圧縮などで集計が欠ける場合があります。「—」は記録なしです。「依頼数の数え方」で読み取れたファイル数を確認できます。初版は組み込みコマンドを除いています。

## Privacy / プライバシー

The local generator reads agent settings, skill metadata and history under `~/.codex`, `~/.claude` and `~/.gemini`. It processes these locally. Reports include skill names, descriptions in their original language and usage statistics. Diagrams are suggestions based on keywords. Keep the generated `private/` folder to yourself.

端末内の上記フォルダーからAIの設定、スキル情報、履歴を読み、端末内で集計します。個人用レポートにはスキル名、原文の説明、利用統計が含まれます。図解はキーワードから推定します。生成された `private/` フォルダーは公開しないでください。

## Development / 開発

Rebuild the fictional demo and run offline tests / 架空データのデモを再生成し、オフラインで検証する

```sh
python3 scripts/atlas.py --demo
python3 scripts/test_atlas.py
```

[MIT License / MITライセンス](LICENSE) · 妖精商会

