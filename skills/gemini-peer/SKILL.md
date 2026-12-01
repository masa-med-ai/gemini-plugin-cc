---
name: gemini-peer
description: Gemini（Antigravity CLI `agy`）を、Claude と別系統のピアとして読み取り専用で呼ぶ。設計や方針の相談（advisor・セカンドオピニオン）、コードや差分のレビュー、原因調査の別視点に使う。「Geminiに聞いて」「Geminiの意見も」「Geminiにレビューさせて」「agyでレビュー」「Geminiをアドバイザーに」などで使う。質問や差分を外部サービス（Google）へ送るので、ユーザーが Gemini の意見を求めたときに使う。日本語文章のリライトは gemini-rewrite-ja、画像生成は gemini-image を使う。
---

# Gemini ピア（相談・レビュー）

`agy` を `--mode plan`（読み取り専用）で呼び、Gemini の見解を受け取る。Claude の下請けではなく、対等なピアとして扱う。結論の採否と検証は Claude が行う。

## 呼び方

```bash
# 相談: 質問を stdin で渡す。-C は読ませたいリポジトリ
"${CLAUDE_PLUGIN_ROOT}/skills/gemini-peer/scripts/gemini-ask.sh" -C /path/to/repo <<'EOF'
（質問）
EOF

# レビュー: -d BASE で `git diff BASE` を添える（HEAD なら未コミットの変更、main ならブランチ全体）
"${CLAUDE_PLUGIN_ROOT}/skills/gemini-peer/scripts/gemini-ask.sh" -C /path/to/repo -d HEAD <<'EOF'
この差分をレビューしてください。観点: 正しさ、境界条件、既存コードとの不整合。
重要度順に、file:line と再現条件を付けて挙げてください。
EOF
```

- 既定モデルは `gemini-4-neon-high`。難問は `-m gemini-4-neon-xhigh`、軽い確認は `-m gemini-4-hydrogen-high`。`gemini-*` 以外は拒否する（agy は `claude-*` も出すが、独立した目にならない）。
- 数分かかる。Bash の timeout は 600000ms にするか、`run_in_background` で走らせる。
- `no output produced — a tool required the "command" permission` と出て答えが空なら、Gemini がシェルコマンドを走らせようとして止まっている。必要な情報（差分、ログ、テスト結果）をプロンプトに貼って再実行する。`--dangerously-skip-permissions` や agy の許可設定の変更で通さない。
- 未追跡ファイルは `git diff` に出ない。新規ファイルのレビューは、プロンプトでファイルのパスを名指しして読ませる。

## プロンプトの書き方

- **独立性を保つ。** 自分の結論や仮説は書かない。目的、対象ファイル、制約、すでに除外した事実だけを渡す。
- 相談では「選択肢を比べて1つ推し、何が分かれば結論が変わるか」まで求める。
- レビューでは観点と出力形式（重要度順、file:line、再現条件）を指定する。

## 結果の扱い

- Gemini の指摘は主張であって事実ではない。採用する前に該当コードを自分で読んで確かめる。
- 自分の見解と食い違ったら、どちらが正しいかを根拠（コード、テスト、文書）で決め、決め手をユーザーに伝える。

## 送ってはいけないもの

Gemini は Google の外部サービス。個人を特定しうる情報（患者情報など）、所属機関のメール本文、認証情報、機密データそのものを含むファイルやリポジトリは渡さない。`-C` で指定したディレクトリは Gemini が読めるので、機密データを置いたリポジトリでは使う前にユーザーに確認する。
