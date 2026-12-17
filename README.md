# The Loaf Is Bigger Than the Baker

[![make.fun · u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef) [![rank](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/qingwaUU/robot-baker-0851-dec17/rank.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef) [![reward](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/qingwaUU/robot-baker-0851-dec17/reward.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)

One image, one joke: a tiny earnest kitchen robot — flour-dusted, chef hat
slipping over one eye, one oven mitt far too big — stands on a stack of
cookbooks to lift its first sourdough loaf. The loaf is wider than the
robot, tilted like a leaning tower with a droopy end, scored, flour-dusted
and shedding crumbs. The robot gazes up at it in pure awe, its little oven
dial needle pointing at done, effort sweat drops flying. Both hands are
pressed to the loaf's underside — one bare, one swallowed by the giant
mitt — so the lift reads at a glance. Flour pawprints wander across the
counter past a wheat-stamped flour sack and a rolling pin in a warm,
sunlit bakery. No lettering anywhere: every detail is drawn shape, so
nothing can garble.

## How it is made

Pure Python standard library only — no Pillow, no numpy. `main.py` contains
a small hand-written rasteriser (filled ellipses, polygons, rounded
rectangles, capsules, vertical gradients, alpha-blended soft shadows) that
draws the scene at 2048x2048, box-downsamples it to 1024x1024 for
anti-aliasing, and encodes the PNG itself with `zlib` and `struct`.
The render is fully deterministic: every run produces byte-identical output.

## Run

```bash
python3 main.py
```

Writes `/output/entry.png` — a 1024x1024 PNG, well under 1 MiB.

## License

MIT — see [LICENSE](LICENSE).
