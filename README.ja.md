# gemini-plugin-cc

[English](README.md)

Antigravity CLI（`agy`）経由で Gemini を呼ぶ Claude Code プラグインです。作業の主体は Claude のままで、Gemini は別系統のモデルとして意見や仕上げを担当します。

| 中身 | 役割 |
|---|---|
| スキル `gemini-peer` | Gemini にセカンドオピニオンやコード・差分のレビューを頼む。読み取り専用（`agy --mode plan`） |
| エージェント `gemini` | 同じスクリプトへ依頼を転送するだけのサブエージェント。回答をメインの文脈に溜めたくないときに使う |
| スキル `gemini-rewrite-ja` | Claude が書いた日本語を Gemini に書き直させ、数値・引用番号・コード・URL・見出し・表・長さを機械的に照合する。不合格の部分は原文に戻す |
| スキル `gemini-image` | Gemini の画像生成で画像を作り、作業ディレクトリ配下に保存する |

## 必要なもの

- Claude Code
- Antigravity CLI `agy`（導入とログイン済み。`agy` 1.5.21 で開発）
- `python3`（標準ライブラリのみ。`gemini-rewrite-ja` 用）
- `git`（差分レビュー用）

## インストール

```
/plugin marketplace add masa-med-ai/gemini-plugin-cc
/plugin install gemini@gemini-plugin-cc
```

インストール後に新しいセッションを始めると、`gemini:gemini-peer`、`gemini:gemini-rewrite-ja`、`gemini:gemini-image` として使えます。

## 使い方

ふつうの言葉で頼みます。

- 「この設計を Gemini にも聞いて」
- 「未コミットの差分を Gemini にレビューさせて」
- 「この記事を Gemini でリライトして」
- 「Gemini でアイキャッチ画像を作って」

スクリプトを直接実行することもできます。

```bash
# 相談・レビュー。-C は Gemini に読ませるリポジトリ、-d BASE で `git diff BASE` を添える
skills/gemini-peer/scripts/gemini-ask.sh -C /path/to/repo -d HEAD <<'EOF'
この差分を、正しさと境界条件の観点でレビューしてください。
EOF

# 日本語リライト。--diff で変わった文だけを並べて表示する
python3 skills/gemini-rewrite-ja/scripts/gemini_rewrite.py IN.md -o OUT.md --genre doc --diff
```

## モデル

既定は `gemini-4-neon-high`（相談・リライト）と `gemini-4-hydrogen-high`（画像）です。`-m` / `--model`、または環境変数 `GEMINI_PEER_MODEL`、`GEMINI_REWRITE_MODEL` で変えられます。指定できるのは `gemini-*` だけです。`agy` は Claude のモデルも扱えますが、それでは別系統の目になりません。

## データの扱い

- 渡した内容（プロンプト、差分、原稿、`-C` で指定したディレクトリ配下のファイル）は、`agy` を通じて Google に送られます。患者を特定しうる情報、認証情報、機密データは送らないでください。
- `gemini-rewrite-ja` は、患者ID・カルテ番号・生年月日などの目印に当たると終了コード 3 で止まります。これは粗い安全網で、匿名化の代わりにはなりません。
- `gemini-peer` と `gemini-rewrite-ja` は `agy` を plan モードで動かし、ファイルの変更とシェルコマンドの実行をしないよう Gemini に指示しています。`gemini-image` は画像を保存するため、plan モードを使いません。

## 注意

- 個人による非公式のプロジェクトです。Google、Anthropic とは関係がなく、両社の承認も受けていません。
- Gemini の回答は主張であって事実ではありません。スキルは、採用する前に Claude が自分で確かめるよう指示しています。

## ライセンス

MIT
