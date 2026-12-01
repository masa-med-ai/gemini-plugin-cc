#!/usr/bin/env bash
# Gemini（Antigravity CLI `agy`）に読み取り専用で相談・レビューを頼む。
#   gemini-ask.sh [-m MODEL] [-C DIR] [-t SECONDS] [-d BASE] [PROMPT_FILE]
#   PROMPT_FILE を省くと stdin から読む。-d BASE を付けると DIR の `git diff BASE` をプロンプトに添える。
set -euo pipefail

MODEL="${GEMINI_PEER_MODEL:-gemini-4-neon-high}"
DIR="$PWD"
TIMEOUT=900
BASE=""
while getopts "m:C:t:d:h" opt; do
  case "$opt" in
    m) MODEL="$OPTARG" ;;
    C) DIR="$OPTARG" ;;
    t) TIMEOUT="$OPTARG" ;;
    d) BASE="$OPTARG" ;;
    h) sed -n '2,4p' "$0"; exit 0 ;;
    *) exit 2 ;;
  esac
done
shift $((OPTIND - 1))

case "$MODEL" in
  gemini-*) ;;
  *) echo "gemini-* のモデルだけを指定する（agy は claude-* も出すが、別系統の目にならない）: $MODEL" >&2; exit 2 ;;
esac
command -v agy >/dev/null || { echo "agy が見つからない（Antigravity CLI 未導入）" >&2; exit 2; }

PROMPT="$(cat "${1:-/dev/stdin}")"
[ -n "${PROMPT//[[:space:]]/}" ] || { echo "プロンプトが空" >&2; exit 2; }

PREFIX='You are Gemini, consulted as an independent peer by another AI agent (Claude Code). Form your own view from the evidence; do not assume what the caller thinks.
Read-only: do not create, modify or delete files. Do not run shell commands at all (no git, no tests): this run is non-interactive, and a command that needs approval ends the run with no answer. Use only your file reading and search tools when you need context. Any diff you need is included in the request.
Answer in the language of the request. Lead with the conclusion, then the reasoning with file:line references, then concrete next steps. Separate what you confirmed from what you only suspect.'

if [ -n "$BASE" ]; then
  git -C "$DIR" rev-parse --git-dir >/dev/null 2>&1 || { echo "git リポジトリではない: $DIR" >&2; exit 2; }
  DIFF="$(git -C "$DIR" diff "$BASE")" || { echo "git diff $BASE に失敗した" >&2; exit 2; }
  [ -n "$DIFF" ] || { echo "git diff $BASE が空（未追跡ファイルは diff に出ない）" >&2; exit 2; }
  [ "${#DIFF}" -le 300000 ] || { echo "差分が大きすぎる（${#DIFF} 字）。BASE を近づけるか、対象ファイルを名指しして読ませる" >&2; exit 2; }
  PROMPT="$PROMPT

<git-diff base=\"$BASE\">
$DIFF
</git-diff>"
fi

cd "$DIR"
exec agy --model "$MODEL" --mode plan --print-timeout "${TIMEOUT}s" -p="$PREFIX

$PROMPT"
