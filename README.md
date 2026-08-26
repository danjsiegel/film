# Film Development Calculator

Streamlit app for C-41 film development with Cinestill liquid chemistry. Served locally via Tailscale. Combines a push/pull time calculator with an interactive darkroom timer, batch tracking, and mix helper — optimized for tablet use at the wet bench.

## Run

```bash
uv sync
uv run film
```

## Sounds

The darkroom timer plays local MP3 cues instead of synth beeps. Drop your own files into
`sounds/` to override; that directory is gitignored, so your custom sounds stay local and are
never committed or shared.

| File | When it plays |
| --- | --- |
| `alert.mp3` | Agitation countdown (3-2-1) and "prepare to dump" lead-in |
| `do_it.mp3` | "AGITATE NOW" cue — the moment you perform the action |
| `end_of_section.mp3` | When any step finishes |
| `all_done.mp3` | When the entire batch is complete |

If a file is missing from `sounds/`, the app falls back to the committed defaults in
`sounds/defaults/` (which are tracked in git), so a fresh checkout always has working audio.
