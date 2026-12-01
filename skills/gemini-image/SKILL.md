---
name: gemini-image
description: Gemini（Antigravity CLI `agy` の画像生成ツール、Nano Banana 2）でイラスト・画像を1枚〜数枚生成し、作業ディレクトリ配下に保存する。「Geminiで画像を作って」「Geminiでイラスト生成」「Nano Bananaで」「agyで画像」など、Gemini を名指しした画像生成で使う。
---

# Gemini 画像生成

`agy` の組み込み画像生成で画像を作り、**作業ディレクトリ（cwd）配下**に保存する。

## 手順

1. **前提確認**（初回のみ）
   ```bash
   which agy && agy --version
   ```
   無ければユーザーに伝えて止まる。

2. **保存先を決める**
   - `<cwd>/<内容がわかる英語kebab-case名>.png`
   - 同名ファイルがあれば上書きせず、`-2`, `-3` … を付ける。

3. **プロンプトを組む**（英語で書くと安定する）
   - 用途と縦横比（16:9 のアイキャッチ、1:1 の Instagram、9:16 の Reel）
   - 画風、雰囲気、主要モチーフ
   - 制約：実在のロゴを入れない。読める文字は最小限にする。医療画像は臨床的に節度ある表現にする
4. **実行**（保存先のディレクトリで走らせる。agy は cwd の中にしか書けない）
   ```bash
   OUT="$(pwd)/<name>.png"
   agy --model gemini-4-hydrogen-high --print-timeout 420s \
     -p="Use your image generation tool to create ONE image and save it as $OUT.
   <プロンプト本文>
   After saving, print the absolute file path only." 2>&1 | tail -5
   ls -la "$OUT" && file "$OUT"
   ```
   - 1枚あたり1〜2分。Bash の timeout は 480000ms にする。
   - `-p` は必ず `-p="..."` の形で書く（`-p` の直後に別のフラグを置くと、それがプロンプトとして読まれる）。
   - 出力は 1376×768 前後。大きいサイズが要るなら、生成後に別の手段で拡大する。
   - 原本は `~/.gemini/antigravity-cli/brain/<会話ID>/` にも残る。

5. **確認と報告**
   - Read ツールで画像を開いて中身を確かめる（意図とのずれ、崩れた文字、不適切な描写）。
   - 「保存先パス・描かれている内容・作り直しの選択肢」を簡潔に伝える。

## 注意
- 画像は外部サービス（Google）で作られる。患者情報や未公開データをプロンプトに入れない。
- 複数枚は1枚ずつ別名で保存する。別々の Bash 呼び出しで並列に走らせてよい。
