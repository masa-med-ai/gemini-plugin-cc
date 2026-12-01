#!/usr/bin/env python3
"""Gemini（Antigravity CLI `agy`）で日本語原稿をリライトし、機械チェックの結果を返す。

    gemini_rewrite.py INPUT -o OUTPUT [--genre paper|sns|blog|doc] [--note "..."] [--diff]
    gemini_rewrite.py --check-only ORIGINAL REWRITTEN [--diff]

終了コード: 0=完了（差し戻しがあれば報告に出る） / 2=agy を呼べない・全チャンク失敗 / 3=機微情報の疑いで送信を中止
"""
import argparse
import collections
import concurrent.futures as cf
import difflib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRIEF = HERE.parent / "references" / "brief.md"
DEFAULT_MODEL = os.environ.get("GEMINI_REWRITE_MODEL", "gemini-4-neon-high")

GENRES = {
    "paper": "学術論文・抄録・研究計画書。常体と学術用語、統計の記述、引用番号を厳密に保つ。くだけた言い回しにしない。",
    "sns": "SNS投稿・リール台本・キャプション。書き手の口調、勢い、絵文字、ハッシュタグ、改行の位置を保つ。原稿より長くしない。",
    "blog": "ブログ・note記事。書き手の一人称と語り口を保つ。",
    "doc": "報告書・提案書・解説文書。見出しと箇条書きの構造を保つ。",
}

# 患者を特定しうる記載の目印。当たったら送信せずに止める。
SENSITIVE = [r"患者\s*(ID|番号)", r"カルテ\s*(番号|No)", r"診察券", r"生年月日", r"(氏名|患者名)\s*[:：]"]

NUM = re.compile(r"[-−+]?\d+(?:,\d{3})*(?:\.\d+)?%?")
CITE = re.compile(r"\[\d+(?:\s*[-–,]\s*\d+)*\]|\[@[^\]\n]+\]")
FENCE = re.compile(r"^(```|~~~).*?^\1\s*$", re.S | re.M)
INLINE = re.compile(r"`[^`\n]+`")
URL = re.compile(r"https?://[^\s<>\[\]()（）「」『』【】、。，．]+")
LATIN = re.compile(r"[A-Za-z][A-Za-z0-9_+-]*[A-Za-z0-9]")
HEADING = re.compile(r"^(#{1,6})\s+(.*)$", re.M)
ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s", re.M)
ROW = re.compile(r"^\s*\|.*\|\s*$", re.M)
HEDGES = ["と考えられ", "と考えてい", "かもしれ", "可能性", "と思", "ように思", "ようだ", "ようです", "とされ",
          "らしい", "でしょう", "だろう", "予定", "示唆", "おそれ", "印象", "分かりません", "不明"]


def norm(s):
    return unicodedata.normalize("NFKC", s)


def body_len(s):
    return len(re.sub(r"\s", "", s))


def counter_diff(a, b):
    """(a にあって b で減ったもの, b で増えたもの)"""
    ca, cb = collections.Counter(a), collections.Counter(b)
    return sorted((ca - cb).elements()), sorted((cb - ca).elements())


def check(orig, new):
    """hard: 差し戻しの対象。soft: Claude が読み比べる手がかり。"""
    hard, soft = [], []
    o, n = norm(orig), norm(new)
    if not n.strip():
        return ["出力が空"], soft, 0.0
    lo, ln = body_len(FENCE.sub("", o)), body_len(FENCE.sub("", n))
    ratio = ln / lo if lo else 1.0
    lo_h, hi_h = (0.6, 1.4) if lo < 200 else (0.75, 1.25)
    if not lo_h <= ratio <= hi_h:
        hard.append(f"長さが原文の {ratio:.2f} 倍（要約または加筆の疑い）")
    elif not 0.85 <= ratio <= 1.12:
        soft.append(f"長さが原文の {ratio:.2f} 倍")

    def pair(label, rx, target, strip=None):
        fa = [strip(x) if strip else x for x in rx.findall(o)]
        fb = [strip(x) if strip else x for x in rx.findall(n)]
        lost, added = counter_diff(fa, fb)
        if lost:
            target.append(f"{label}が消えた: {', '.join(lost[:12])}")
        if added:
            target.append(f"{label}が増えた: {', '.join(added[:12])}")

    o_fence = [m.group(0) for m in FENCE.finditer(o)]
    n_fence = [m.group(0) for m in FENCE.finditer(n)]
    if collections.Counter(o_fence) != collections.Counter(n_fence):
        hard.append("コードブロックが原文と一致しない")
    o2, n2 = FENCE.sub("", o), FENCE.sub("", n)
    o, n = o2, n2
    pair("引用番号", CITE, hard, strip=lambda x: re.sub(r"\s", "", x))
    pair("コード", INLINE, hard)
    pair("URL", URL, hard, strip=lambda x: x.rstrip(".,"))
    pair("英字の語", LATIN, soft)
    mask = lambda t: URL.sub(" ", INLINE.sub(" ", CITE.sub(" ", t)))
    o, n = mask(o), mask(n)
    pair("数値", NUM, hard, strip=lambda x: x.replace(",", "").replace("−", "-").lstrip("+"))

    ho, hn = HEADING.findall(o), HEADING.findall(n)
    if [h[0] for h in ho] != [h[0] for h in hn]:
        hard.append(f"見出しの数か階層が違う（原文 {len(ho)} / 出力 {len(hn)}）")
    else:
        changed = [f"「{a[1]}」→「{b[1]}」" for a, b in zip(ho, hn) if a[1].strip() != b[1].strip()]
        if changed:
            soft.append("見出しの文言が変わった: " + " / ".join(changed[:6]))
    if len(ITEM.findall(o)) != len(ITEM.findall(n)):
        soft.append(f"箇条書きの項目数が違う（原文 {len(ITEM.findall(o))} / 出力 {len(ITEM.findall(n))}）")
    if len(ROW.findall(o)) != len(ROW.findall(n)):
        hard.append(f"表の行数が違う（原文 {len(ROW.findall(o))} / 出力 {len(ROW.findall(n))}）")

    hedge = []
    for h in HEDGES:
        a, b = o.count(h), n.count(h)
        if a != b:
            hedge.append(f"{h} {a}→{b}")
    if hedge:
        soft.append("言い切りの強さに関わる語の数が変わった: " + ", ".join(hedge))
    keitai = lambda s: len(re.findall(r"(?:です|ます|でした|ました|ません)[。\n]", s))
    jotai = lambda s: len(re.findall(r"(?:である|だ|だった|ない)[。\n]", s))
    if (keitai(o) > jotai(o)) != (keitai(n) > jotai(n)) and keitai(o) + jotai(o) >= 3:
        soft.append("常体と敬体の比率が逆転した")
    return hard, soft, ratio


def split_chunks(text, max_chars):
    """見出しの前で分け、大きすぎる節は空行で分け、上限まで隣どうしをまとめる。"""
    def toggle(line, fence):
        m = re.match(r"^\s{0,3}(```|~~~)", line)
        if not m:
            return fence
        if fence is None:
            return m.group(1)
        return None if m.group(1) == fence else fence

    blocks, cur, fence = [], [], None
    for line in text.split("\n"):
        if fence is None and re.match(r"^#{1,6}\s", line) and any(x.strip() for x in cur):
            blocks.append(cur)
            cur = []
        cur.append(line)
        fence = toggle(line, fence)
    if cur:
        blocks.append(cur)

    pieces = []
    for block in blocks:
        if len("\n".join(block)) <= max_chars:
            pieces.append(block)
            continue
        cur, fence = [], None
        for line in block:
            fence = toggle(line, fence)
            if fence is None and not line.strip() and len("\n".join(cur)) >= max_chars * 0.5:
                pieces.append(cur)
                cur = []
                continue
            cur.append(line)
        if cur:
            pieces.append(cur)

    chunks, cur = [], []
    for piece in pieces:
        if cur and len("\n".join(cur + piece)) > max_chars:
            chunks.append("\n".join(cur).strip("\n"))
            cur = []
        cur = cur + ([""] if cur and cur[-1].strip() else []) + piece if cur else list(piece)
    if cur:
        chunks.append("\n".join(cur).strip("\n"))
    return [c for c in chunks if c.strip()]


def clean(out, orig):
    s = out.strip()
    s = re.sub(r"^<原稿>\s*", "", s)
    s = re.sub(r"\s*</原稿>$", "", s)
    m = re.match(r"^```(?:markdown|md)?\s*\n(.*)\n```$", s, re.S)
    if m and not orig.lstrip().startswith("```"):
        s = m.group(1)
    return s.strip()


def call_agy(prompt, model, timeout, workdir):
    cmd = ["agy", "--model", model, "--mode", "plan", "--print-timeout", f"{timeout}s", f"-p={prompt}"]
    r = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, timeout=timeout + 60)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:400] or f"agy exit {r.returncode}")
    return r.stdout


def rewrite_chunk(i, total, chunk, brief, model, timeout, workdir):
    part = f"\n（この原稿は文書の一部です: 第{i + 1}部分／全{total}部分。導入や結びを足さず、この部分だけを書き直す。）" if total > 1 else ""
    prompt = f"{brief}{part}\n\n<原稿>\n{chunk}\n</原稿>"
    base = {"i": i + 1, "chars_in": body_len(chunk), "soft": [], "text": chunk}
    reasons = []
    for attempt in (1, 2):
        try:
            out = clean(call_agy(prompt, model, timeout, workdir), chunk)
        except Exception as e:  # noqa: BLE001
            reasons.append(f"{attempt}回目: agy 呼び出し失敗: {e}")
            continue
        hard, soft, ratio = check(chunk, out)
        if not hard:
            return {**base, "status": "ok" if attempt == 1 else "retried", "hard": [], "soft": soft,
                    "text": out, "chars_out": body_len(out)}
        reasons += [f"{attempt}回目: {h}" for h in hard]
    return {**base, "status": "reverted", "hard": reasons}  # 2回とも不合格: 原文のまま返す


def sentences(s):
    return [x.strip() for x in re.split(r"(?<=[。！？!?])|\n", s) if x and x.strip()]


def sentence_diff(orig, new):
    lines = difflib.unified_diff(sentences(orig), sentences(new), "原文", "リライト", n=0, lineterm="")
    return "\n".join(l for l in lines if not l.startswith("@@"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("rewritten", nargs="?", help="--check-only のときの比較対象")
    ap.add_argument("-o", "--output")
    ap.add_argument("--genre", choices=sorted(GENRES))
    ap.add_argument("--note", help="読み手・用途・字数上限など、リライトに渡す補足（1〜2文）")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--max-chars", type=int, default=2000, help="1回に送る文字数の上限")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=420, help="1チャンクあたりの秒数")
    ap.add_argument("--diff", action="store_true", help="変わった文だけを並べて表示する")
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--allow-flagged", action="store_true", help="機微情報の目印に当たっても送る（ユーザーの確認後のみ）")
    a = ap.parse_args()

    orig = sys.stdin.read() if a.input == "-" else Path(a.input).read_text(encoding="utf-8")

    if a.check_only:
        if not a.rewritten:
            ap.error("--check-only には ORIGINAL と REWRITTEN が必要")
        new = Path(a.rewritten).read_text(encoding="utf-8")
        hard, soft, ratio = check(orig, new)
        print(f"長さ比 {ratio:.2f}")
        print("要差し戻し:", *(hard or ["なし"]), sep="\n  ")
        print("読み比べる点:", *(soft or ["なし"]), sep="\n  ")
        if a.diff:
            print("\n--- 変わった文 ---\n" + sentence_diff(orig, new))
        return 1 if hard else 0

    if not a.output:
        ap.error("-o OUTPUT が必要")
    if not a.model.startswith("gemini-"):
        ap.error("gemini-* のモデルだけを指定する（agy は claude-* も出すが、別系統の目にならない）")
    if not shutil.which("agy"):
        print("agy が見つからない（Antigravity CLI 未導入）", file=sys.stderr)
        return 2
    hits = [p for p in SENSITIVE if re.search(p, orig)]
    if hits and not a.allow_flagged:
        print("送信を中止: 患者を特定しうる記載の目印に当たった → " + ", ".join(hits), file=sys.stderr)
        print("該当箇所を除くか、ユーザーに確認してから --allow-flagged を付ける。", file=sys.stderr)
        return 3

    brief = BRIEF.read_text(encoding="utf-8").rstrip()
    extra = []
    if a.genre:
        extra.append(f"文書の種類: {GENRES[a.genre]}")
    if a.note:
        extra.append(f"補足: {a.note}")
    if extra:
        brief += "\n\n## この原稿について\n" + "\n".join(f"- {x}" for x in extra)

    chunks = split_chunks(orig, a.max_chars)
    workdir = tempfile.mkdtemp(prefix="gemini-rewrite-")  # 空の作業場所で走らせ、手元のファイルを読ませない
    try:
        with cf.ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
            results = list(ex.map(lambda t: rewrite_chunk(t[0], len(chunks), t[1], brief, a.model, a.timeout, workdir),
                                  enumerate(chunks)))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    new = "\n\n".join(r["text"] for r in results) + "\n"
    Path(a.output).write_text(new, encoding="utf-8")

    done = [r for r in results if r["status"] in ("ok", "retried")]
    print(f"モデル {a.model} / {len(chunks)} チャンク / リライト採用 {len(done)} / 原文のまま {len(results) - len(done)}")
    print(f"出力: {a.output}")
    for r in results:
        head = chunks[r["i"] - 1].strip().split("\n")[0][:30]
        print(f"[{r['i']}] {r['status']}  {r['chars_in']}字→{r.get('chars_out', '-')}字  （{head}）")
        for h in r["hard"]:
            print(f"    要差し戻し（原文に戻した）: {h}")
        for s in r["soft"]:
            print(f"    読み比べる点: {s}")
    hard, soft, ratio = check(orig, new)
    print(f"全体: 長さ比 {ratio:.2f} / 要差し戻し {len(hard)} / 読み比べる点 {len(soft)}")
    for h in hard:
        print(f"    要差し戻し（全体で不合格。該当箇所を読んで原文に戻す）: {h}")
    if a.diff:
        print("\n--- 変わった文 ---\n" + sentence_diff(orig, new))
    return 0 if done else 2


if __name__ == "__main__":
    sys.exit(main())
