# chess-shorts

Automated chess YouTube Shorts: a talking AI presenter on top, an animated board below,
one opening trap or puzzle per video.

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
brew install ffmpeg stockfish            # macOS
sudo apt install ffmpeg stockfish        # Ubuntu/Debian (stockfish lands in /usr/games)

python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp config.example.yaml config.yaml
cp .env.example .env                     # add API keys
pytest                                   # 12 tests, no API keys needed
```

Keys needed for the default (hybrid) setup:

| Key | Used for | Where |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | Script writing | console.anthropic.com |
| `ELEVENLABS_API_KEY` + `elevenlabs.voice_id` | Narration | elevenlabs.io (paid plan for commercial use) |
| `HEYGEN_API_KEY` + `heygen.avatar_id` or `talking_photo_id` | Talking presenter | app.heygen.com, API settings |
| `youtube.client_secrets` | Uploads | Google Cloud console, OAuth client (Desktop app) |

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

## Daily workflow

```bash
chess-shorts lines                                   # what's in the book
chess-shorts draft blackburne-shilling --duration 40 --level beginner --language en --tone energetic
chess-shorts review-web                              # approve / reject at http://localhost:8765
#   (or: chess-shorts review   for the terminal)
chess-shorts render <job-id>
chess-shorts upload <job-id> --at 2027-01-05T17:00:00Z
chess-shorts queue
```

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
because the presenter and voice are AI.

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
data/openings.yaml
jobs/<job-id>/    job.json, facts.json, script.json, narration.json, work/, short.mp4
```

## Status

Tested end to end with the offline providers. The Claude, ElevenLabs, HeyGen and YouTube calls
follow each vendor's documented API but have not yet run with live keys; expect small fixes on
first live use (HeyGen's API in particular changes often).
