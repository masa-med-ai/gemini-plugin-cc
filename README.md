# gemini-plugin-cc

[日本語](README.ja.md)

A Claude Code plugin that calls Gemini through the Antigravity CLI (`agy`). Claude stays in charge; Gemini is a second model with a different view.

| Component | What it does |
|---|---|
| Skill `gemini-peer` | Asks Gemini for a second opinion or a code/diff review. Read-only (`agy --mode plan`). |
| Agent `gemini` | A thin subagent that forwards a request to the same script, so the answer stays out of the main context. |
| Skill `gemini-rewrite-ja` | Has Gemini rewrite Japanese prose written by Claude, then checks the result mechanically (numbers, citations, code, URLs, headings, tables, length) and reverts chunks that fail. |
| Skill `gemini-image` | Generates an image with Gemini's image tool and saves it under the working directory. |

The skill instructions are written in Japanese.

## Requirements

- Claude Code
- The Antigravity CLI `agy`, installed and signed in (developed with `agy` 1.5.21)
- `python3` (standard library only) for `gemini-rewrite-ja`
- `git` for diff review

## Install

```
/plugin marketplace add masa-med-ai/gemini-plugin-cc
/plugin install gemini@gemini-plugin-cc
```

Start a new session afterwards. The skills appear as `gemini:gemini-peer`, `gemini:gemini-rewrite-ja` and `gemini:gemini-image`.

## Usage

Ask in plain language, for example:

- 「この設計を Gemini にも聞いて」 / "Get Gemini's opinion on this design."
- 「未コミットの差分を Gemini にレビューさせて」
- 「この記事を Gemini でリライトして」
- 「Gemini でアイキャッチ画像を作って」

The scripts can also be run directly:

```bash
# Consultation; -C is the repository Gemini may read, -d BASE attaches `git diff BASE`
skills/gemini-peer/scripts/gemini-ask.sh -C /path/to/repo -d HEAD <<'EOF'
Review this diff for correctness and edge cases.
EOF

# Japanese rewrite with a sentence-level diff of what changed
python3 skills/gemini-rewrite-ja/scripts/gemini_rewrite.py IN.md -o OUT.md --genre doc --diff
```

## Models

The defaults are `gemini-4-neon-high` (peer, rewrite) and `gemini-4-hydrogen-high` (image). Override with `-m` / `--model`, or the environment variables `GEMINI_PEER_MODEL` and `GEMINI_REWRITE_MODEL`. Only `gemini-*` models are accepted: `agy` can also serve Claude models, which would not be an independent view.

## Data and privacy

- Everything you pass (prompts, diffs, manuscripts, and any file under the directory given with `-C`) is sent to Google through `agy`. Do not send patient-identifiable information, credentials or other confidential data.
- `gemini-rewrite-ja` stops with exit code 3 when the text matches a few Japanese markers of patient identifiers (patient ID, chart number, date of birth and so on). This is a coarse safety net, not de-identification.
- `gemini-peer` and `gemini-rewrite-ja` run `agy` in plan mode and tell Gemini not to modify files or run shell commands. `gemini-image` runs without plan mode because it has to write the image file.

## Notes

- This is an unofficial personal project. It is not affiliated with or endorsed by Google or Anthropic.
- Gemini's answers are claims, not facts. The skills tell Claude to verify them before acting on them.

## License

MIT
