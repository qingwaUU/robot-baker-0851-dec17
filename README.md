# It's a Loaf!

[![make.fun · u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef) [![rank](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/qingwaUU/robot-baker-0851-dec17/rank.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef) [![reward](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/qingwaUU/robot-baker-0851-dec17/reward.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)

One image, one joke: a tiny earnest kitchen robot presents its first
sourdough the way a proud new parent presents a newborn. The
hilariously lopsided loaf — high proud shoulder, sagging flopped end,
flour-dusted crown with three scored slashes — is swaddled in a red
gingham tea towel tied with a knot, cradled in both arms. The robot,
flour smudged on its cheek and apron, chef hat slipping, squishes its
rosy cheek against the crust and grins straight at the viewer while a
curl of steam rises into a heart. Deep warm backdrop, cream spotlight
halo, almost no props: the pair fills the frame and reads at a glance.
No lettering anywhere: every detail is drawn shape, so nothing can
garble.

## How it is made

Pure Python standard library only — no Pillow, no numpy. `main.py`
contains a small hand-written rasteriser (scanline polygons and
ellipses, capsules, bezier strokes, vertical gradients, feathered
alpha shading, gingham clipped to the towel silhouette) that draws
the scene at 2048x2048, box-downsamples it to 1024x1024 for
anti-aliasing, and encodes the PNG itself with `zlib` and `struct`.
The render is fully deterministic: every run produces byte-identical
output in a few seconds.

## Run

```bash
python3 main.py
```

Writes `/output/entry.png` — a 1024x1024 PNG, well under 1 MiB.

## License

MIT — see [LICENSE](LICENSE).
