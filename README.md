<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/center-dark.webp">
  <img src="docs/center-light.webp" alt="MangaPoser: one manga figure in the middle, surrounded by figures in similar poses, each with a match percentage">
</picture>

# MangaPoser

Pick a manga figure and see others in the same pose. It runs on your own Mac, and your manga stays there.

It finds every person in your manga, works out how each body is posed in 3D, and ranks them by how close the pose is. The art style, the character and the size on the page don't count.

## What it does

### Find a pose
Start from a pose at the bottom, or select any picture. The number shows how close the match is: dark green is 75% and up, green 55%, yellow 35%.

![Common poses: the poses that turn up most in the library, each with a drawing, a count and a small figure. Selecting one puts it in the middle](docs/common.webp)

### Shapes
The best match sits in the middle and the rest spreads out from it, filling the window for as far as you look, in four families of shapes: circles, panels, columns and hexagons. **Common poses** lists what your library holds most of.

![Four layouts: circles, action panels, leaning columns and hexagons, all with broken outer edges](docs/shapes.webp)

### See how each figure was read
Every page shows its figures, joints and 3D body. Drag the body to turn it.

![A manga page with the figures marked, and a side panel that shows one figure's box, joints and 3D body](docs/page.webp)

### Your whole collection
Choose a folder with one chapter, one series or hundreds of them. MangaPoser sorts out series and chapters, skips copies, and shows its plan first. Your original files are only read, never changed.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/library-dark.webp">
  <img src="docs/library-light.webp" alt="Library: one cover for each series, with a ring that shows how much is scanned">
</picture>

It also:

- **groups figures by character.** You give the name once, and new chapters pick it up.
- **scans quietly**: at full speed, only while you're away, or at night.
- **can rent a graphics card** through [Modal](https://modal.com) or [Runpod](https://runpod.io) for big libraries. It shows the price first and stops at your limit. Measured: about $0.83 for 1,000 pages.
- **has a light and a dark look**, and works on other devices on the same Wi-Fi.

## How it works

![Four steps on one drawing: find the figure, mark the joints, fit a 3D body, compare](docs/steps.webp)

| Step | Model | Test result |
|---|---|---|
| Find figures, faces and panels | Manga109 YOLO | 97% of figures found |
| Mark 13 joints | DWPose (SDPose on a rented card) | 72% in the right place on random figures, 85% on clearer ones |
| Skip close-ups with no pose | made for this app | 82% sorted correctly |
| Tell characters apart | CCIP | 94% matched to the right character |
| Fit a 3D body | SAM 3D Body | 91% face the right way |
| Compare two poses | made for this app | picks the closer pose 81% of the time |

These are small tests on 94 to 232 figures, with the right answers read by eye. More in [METHODS.md](METHODS.md).

A pose needs very little: **21 numbers are enough to redraw it**. [METADATA.md](METADATA.md) shows which ones.

## Before you run it

This repository has the code only. The models, the manga and the database are not in it, so **a fresh copy won't start by itself yet**: it expects a `mangaposer.db` that was already made, and these files in `models/`.

| File | From |
|---|---|
| `manga_detector_m.onnx` | [deepghs/manga109_yolo](https://huggingface.co/deepghs/manga109_yolo) |
| `anime_person.onnx` | [deepghs/anime_person_detection](https://huggingface.co/deepghs/anime_person_detection) |
| `dwpose_l_384.onnx` | [yzd-v/DWPose](https://huggingface.co/yzd-v/DWPose) |
| `ccip_model_feat.onnx` | [deepghs/ccip_onnx](https://huggingface.co/deepghs/ccip_onnx) |
| `sam3d_body.onnx` and `.data` | [gok11/sam-3d-body-onnx](https://huggingface.co/gok11/sam-3d-body-onnx), under Meta's SAM License |

With those in place, on a Mac with [uv](https://docs.astral.sh/uv/), double-click `start.command`. It opens at http://localhost:8765.

There is no password: anyone on your home network can open it while it runs.

## More

- [METHODS.md](METHODS.md): how poses are read and compared, and what didn't help
- [METADATA.md](METADATA.md): every field that is stored
- [CHARACTERS.md](CHARACTERS.md): who is who in 24 series, for naming characters
- [docs/USING.md](docs/USING.md): every page and command

## Credits

**Manga in the pictures:** the [OpenMantra dataset](https://github.com/mantra-inc/open-mantra-dataset) by Mantra Inc. (*Balloon Dream*, *Bound Eye Siora*, *Boureisougi*, *Rasetugari*, *Tencho Isoro*), [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Shown cropped, with lines and labels added. The pictures in `docs/` are under the same license: credit required, no commercial use.

> Ryota Hinami, Shonosuke Ishiwatari, Kazuhiko Yasuda, Yusuke Matsui. *Towards Fully Automated Manga Translation.* AAAI 2021.

**Models:** Manga109 YOLO, person detection and CCIP by deepghs, DWPose by IDEA Research, SDPose by T. S. Liang and others, SAM 3D Body by Meta. Each has its own license.

## License

The code and notes are under the [MIT License](LICENSE). It does not cover the pictures in `docs/` (CC BY-NC 4.0, see Credits), the models (each has its own license, and some may limit commercial use) or any manga.
