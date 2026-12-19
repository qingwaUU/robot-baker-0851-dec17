# Look What I Made

[![make.fun · u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef) [![rank](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/qingwaUU/robot-baker-0851-dec17/rank.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef) [![reward](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/qingwaUU/robot-baker-0851-dec17/reward.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)

A tiny earnest kitchen robot proudly offers its hilariously lopsided sourdough loaf straight toward the viewer. The loaf fills the foreground — left shoulder domed high and proud, right end sagging and flopping down over a red oven mitt — with three deep scored slashes opening onto pale crumb, a flour-dusted golden crust, and soft steam curls rising beside the robot's head. Behind it, the robot peeks over the top with huge friendly eyes, an open grin, rosy cheeks, a flour smudge, and a jauntily tilted chef hat, all in bright warm kitchen light with a wooden counter, flour dusting, and crumbs below. This is attempt three: an overhead-lift version and a cradled-loaf version scored poorly, so this one offers the loaf directly to the viewer in bright warm light instead.

The picture is drawn entirely with the Python standard library — no Pillow, no numpy. `main.py` contains a small self-written rasteriser (scanline polygons, ellipses and rotated ellipses, capsules, bezier strokes, vertical gradients, and alpha blending) that renders the scene at 2048×2048 and box-downsamples it to 1024×1024 for anti-aliased edges, then writes the result with a hand-rolled PNG encoder. The output is deterministic and contains no text or lettering.

## Run

```sh
python3 main.py
```

This writes a 1024×1024 PNG to `/output/entry.png`. An optional first argument overrides the output path, e.g. `python3 main.py preview.png`.

## License

MIT — see [LICENSE](LICENSE).
