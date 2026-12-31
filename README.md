# inca: it is an instrument and a canvas

A grid of coloured characters that is a picture and a sound at once. Agents are given it with one short prompt and make a film; we compare what different models make.

Read the post: [Eliciting musical creativity from AI agents](https://kmaherx.github.io/projects/eliciting-musical-creativity/). All the films are in the [gallery](https://kmaherx.github.io/films/).

- `medium/` — the rules (`medium.py`), film to pictures (`look.py`), film to sound (`listen.py`), and both as one video (`export.py`). This is all an agent gets.
- `prompts/` — what an agent is told
- `harness/` — runs one agent in Prime Agent, offline, with the API keys kept out of its reach
- `settings.yaml` — models, prices and limits
- `site/pack.py` — gets films ready for the web page, which lives in `kmaherx.github.io/films/`

```bash
python3 harness/api_relay.py &                    # reads the API keys from ../.env
sudo python3 harness/run.py first_sol sol62       # -> runs/first_sol/film.mp4
```

The computer needs `ffmpeg`, `numpy`, `pillow`, `pyyaml`, and Prime Agent 0.10.10 installed for a user called `player`, who also needs `numpy` and `pillow` and must not be able to read this repo or `../.env`. Run it on a computer you can throw away: each run first stops everything `player` is running.
