# chess-shorts

Automated chess YouTube Shorts for **Yanni Chess** ([@yannichess](https://www.youtube.com/@yannichess)):
an AI presenter (Yanni) on top, an animated board below, one opening trap or puzzle per day at
5 pm Toronto time. A non-commercial experiment that follows YouTube policy: AI disclosure on
every upload, no real-person likeness, no repetitive content.

Full documentation: https://claude.ai/artifact/Hhn4dnAd6q3w5Eg1uADTy4

```
topic (curated line) -> Stockfish facts -> Claude script -> validator -> HUMAN APPROVAL
      -> voice (ElevenLabs) -> board animation + avatar (HeyGen) -> FFmpeg compose -> YouTube upload
```

Nothing paid (voice, avatar) runs until a person approves the script. Moves always come from
`data/openings.yaml` or a puzzle, never from the LLM, and the validator rejects scripts that
claim outcomes Stockfish does not support or name squares outside the line.

## Setup

```bash
# system tools
brew install ffmpeg stockfish cairo      # macOS (subtitles are drawn in Python, no libass needed)
sudo apt install ffmpeg stockfish libcairo2   # Ubuntu/Debian (stockfish lands in /usr/games)

python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp config.example.yaml config.yaml
cp .env.example .env                     # add API keys
pytest                                   # 18 tests, no API keys needed
```

Keys needed for the default (hybrid) setup:

| Key | Used for | Where |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | Script writing | console.anthropic.com |
| `ELEVENLABS_API_KEY` + `elevenlabs.voice_id` | Narration | elevenlabs.io (paid plan for commercial use) |
| `HEYGEN_API_KEY` + `heygen.avatar_id` or `talking_photo_id` | Talking presenter | app.heygen.com, API settings |
| `youtube.client_secrets` | Uploads | Google Cloud console, OAuth client (Desktop app) |
| `LICHESS_TOKEN` | Opening names and real-game statistics | lichess.org, free account |

## Try it offline first

No keys needed: template script, espeak voice, placeholder avatar.

```yaml
# config.yaml
providers: {script: template, voice: espeak, avatar: static}
```

```bash
chess-shorts run mortimer-trap --auto-approve --duration 30
# -> jobs/<id>/short.mp4
```

## Weekly routine for daily Shorts

One Short a day, prepared once a week:

```bash
chess-shorts plan --days 7          # drafts the next 7 unused lines, one per day at 17:00 (channel time)
chess-shorts review-web             # approve / reject each script at http://localhost:8765
chess-shorts render-approved        # voice + board + avatar for every approved script
chess-shorts upload <job-id>        # each upload is scheduled for its own day automatically
chess-shorts queue                  # status, publish dates, and how many unused lines are left
```

Until the YouTube API audit passes, uploads stay private: schedule each one in YouTube
Studio instead (Visibility > Schedule), using the date `queue` shows.

Single videos still work: `chess-shorts draft <line> ...`, `review`, `render`, `upload --at ISO_TIME`.

Rejecting a script requires a note; the note is fed into the next draft automatically.

### Parameters

| Flag | Values |
| --- | --- |
| `--duration` | 20-60 seconds (about 2.5 spoken words per second) |
| `--level` | beginner, intermediate, advanced |
| `--language` | en, ru, es, de, fr, ... (Claude writes it; ElevenLabs multilingual voices read it) |
| `--tone` | energetic, calm, teacher |
| `--cta` | subscribe, lead_magnet, none |

Defaults live in `config.yaml` under `defaults`.

## Lichess: the primary source

- **Traps:** with `LICHESS_TOKEN` set (free token, no scopes: lichess.org/account/oauth/token/create),
  every draft queries the Lichess opening explorer at the audience's rating level for the official
  opening name, how many games reach the trap, and how often players actually fall for it.
  `chess-shorts lichess-stats mortimer-trap` shows the numbers for all three levels.
- **Puzzles:** download `lichess_db_puzzle.csv.zst` from database.lichess.org (CC0), then e.g.
  `chess-shorts import-puzzles lichess_db_puzzle.csv.zst --themes fork,pin,backRankMate --rating 800-1600 --limit 50`.
  Imported puzzles keep their Lichess themes, rating and link, and the description credits Lichess.

## Explanation checks

1. `tactics.py` detects the motifs that really occur (fork, pin, discovered attack, double check,
   smothered and back-rank mate), named like Lichess themes; puzzle themes are added on top.
2. The validator rejects scripts that name a tactic not in that list, or quote a percentage
   Lichess data does not back.
3. With `providers.critic: claude`, an independent model fact-checks each explanation against the
   engine analysis; its findings show as warnings on the review page.

## Adding content

Add traps or puzzles to `data/openings.yaml`, then run `chess-shorts check-book` to confirm every
move is legal and Stockfish agrees the line wins. `key_ply` marks the move the video is about.

## Providers

Each stage is swappable in `config.yaml` -> `providers`:

| Stage | Default | Alternatives |
| --- | --- | --- |
| script | `claude` | `template` (offline, English, for tests) |
| voice | `elevenlabs` | `piper` (free, local, needs a voice model), `espeak` (tests only) |
| avatar | `heygen` | `static` (placeholder); add LivePortrait/SadTalker in `chess_shorts/avatar/` |

## YouTube

1. Create each language channel by hand (Brand Account per channel). Google has no API for this.
2. Create a Google Cloud project, enable YouTube Data API v3, create an OAuth client (Desktop),
   save it as `secrets/client_secret.json`.
3. `chess-shorts auth en`, pick the English channel in the browser. Repeat per language.
4. **Submit the YouTube API audit form early.** Until the project passes, every API upload is
   locked to private and must be published by hand in YouTube Studio.

Every upload sets `containsSyntheticMedia: true` (YouTube's altered/synthetic content disclosure),
because the presenter and voice are AI, and appends a description footer naming the sources
(Stockfish, Lichess) and stating that Yanni is an AI-generated presenter. Override the footer
with `description_footer` under the channel in `config.yaml`.

Set the OAuth consent screen to **In production**; in Testing the token expires after 7 days.
Pinned comments need the channel verified for advanced features (Studio > Settings > Channel >
Feature eligibility).

## Layout

```
chess_shorts/
  cli.py          commands
  pipeline.py     draft / approve / reject / render / publish
  lines.py        curated lines -> python-chess boards
  engine.py       Stockfish facts and book verification
  script/         Claude prompt, offline template, validator
  voice/          ElevenLabs (with timestamps), Piper, espeak
  avatar/         HeyGen, static placeholder
  board.py        animated board renderer (python-chess + Pillow -> FFmpeg)
  compose.py      1080x1920 layout, caption, burned-in subtitles, music
  review_web.py   local approval page
  upload/youtube.py
  schedule.py     daily slots, line rotation, remaining stock
  lichess.py      opening explorer + puzzle import
  movelog.py, subtitles.py, fonts.py   overlays
data/openings.yaml          30 traps
data/puzzles_lichess.yaml   54 puzzles (Lichess, CC0)
assets/brand/               profile picture, banner, 3D pieces
assets/fonts/               DejaVu Sans, Montserrat, Inter (+ licenses)
jobs/<job-id>/    job.json, facts.json, script.json, narration.json, work/, short.mp4
```

## Status (Dec 11, 2026)

Runs end to end with live Claude, ElevenLabs, HeyGen and Lichess keys on the Mac; 102 tests pass.
The first Short is live (https://youtube.com/shorts/LAhjgvdcXMA, uploaded by hand). API uploads
wait on the Google Cloud OAuth setup and the YouTube API audit.
