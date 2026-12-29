# Using MangaPoser

Every page, command and folder. For what it is, see the [README](../README.md).

## What is here
Not on GitHub, only on the Mac that made them: the databases, `models/`, `library/`, `sources/`, the pages in `web/`, and the charts and notebook in `results/`.

- `METADATA.md` every stored field and the minimal pose description; `METHODS.md` what each method does; `CHARACTERS.md` the cast.
- `code/test_models.py` tests every model on this computer; `code/minimal_pose.py` tests how little a pose needs; `code/truth_series.txt` and `code/truth_random.txt` the answers from your series (40 chosen, 200 random); `code/add_series.py` loads them.
- `code/` matcher and page reader. `matcher.py` is round 1; `bench/pose_match.py` is the recommended matcher (3D depth + depth tags).
- `code/labels.txt`, `code/bench/labels_new.txt`, `code/bench/depth.txt`: joints and depth read by eye (the answer key).
- `mangaposer.db`: the main database: series, volume, page, character, figure (crop, action, favorite, note) and every pose reading. Built by `code/build_db.py`. Look at the `figure_card` view first.
- `code/draft_meta.txt`: AI-drafted character descriptions and actions, unconfirmed.
- `code/pose.db`: the round-1 database it was built from.
- `models/`: SAM 3D Body (`sam3d_body.onnx` + `.data`, under the SAM License, see `SAM_LICENSE.txt`), manga figure finder, character matcher, DWPose, and the photo-trained models used in the first test.
- `library/`: manga pages. `sources/open-mantra/` is the public test set (CC BY-NC 4.0, non-commercial, credit required).
- `web/`: the Manga pose finder page.
- `results/`: charts, tables and the analysis notebook.

## The app
Double-click `start.command`. It opens at http://localhost:8765, and Terminal shows the address for a MacBook on the same Wi-Fi. There is no password: anyone on your home network can open it while it runs.

Two layouts for the same poses, switched at the bottom of the left side: **Wall** (Pinterest style) and **Center** (best match in the middle, the rest spreading outward, smaller and fainter; drag or scroll to look around). Select any picture to find poses like it.

- **Match colors**: dark green 75% and up, green 55%, yellow 35%, grey below. The number compares poses only.
- **Tune** (side tab): sliders for the ranking: arms, legs, torso and head, facing, page lines or 3D body, character, variety.
- **Just trying** (first in the Library): a mix of pages from every series, other drawing styles and hard poses, sorted by how well the scan went. Cleared when the app closes. Add your own pictures to `sources/styles/`.
- **Light or Dark** (left side): follows your computer until you choose.
- **Side tabs** on the right hold the options and how a figure was scanned.
- **Library**: one cover per series. Inside: its main characters and chapters. Ring: dashed = not scanned, filling = in progress, tick = scanned. Select a dashed ring to scan that chapter.
- **Main characters**: only their poses are kept. The app picks whoever is in at least 3% of a series' poses (nobody is left out until there are 40). Select a face to turn someone on or off; nothing needs scanning again.
- **Add**: *Just try it* (cleared when the app closes), or *Add to library*, with or without scanning. Each file becomes `library/<series>/Ch. N.cbz` and is checked for copies. Originals are only read.
- **Check**: *Body fit*: select the parts that are off, once for a little, twice for wrong. *Closer pose*: pick which of two poses is closer. Answers are kept in `app.db`.
- **Models**: what each model does, its accuracy, memory and speed.

On the first start `app/tidy.py` puts every chapter in `library/<series>/Ch. N.cbz` (old names are kept in `results/moved_files.json`) and adds the OpenMantra test manga (CC BY-NC 4.0, credit required; originals move to `sources/open-mantra`).
Files made by the app: `app.db`, `Removed/` (chapters you removed), `cache/` (safe to delete while the app is closed).

## Run it
Uses [uv](https://docs.astral.sh/uv/). In Terminal, from this folder; the first run installs what it needs into `.venv`.

    uv run python code/read_library.py --time           # speed test, saves nothing
    caffeinate -i uv run python code/read_library.py    # read every page; Ctrl+C pauses, same command carries on
    uv run python code/read_library.py --status         # how much is done
    uv run python code/search.py FIGURE_ID              # closest poses, saved as a picture in results/

    uv run python code/final_test.py                    # how the final model was chosen
    uv run --group old python code/test_models.py       # all the older models too
    uv run python code/minimal_pose.py                  # the minimal metadata test
    cd web && uv run python -m http.server 8000         # the page, at http://localhost:8000

Reading never repeats work: each page and each figure is saved as soon as it is done. Pages are recognised by fingerprint, so renamed files are not read again and copies are skipped. New `.cbz` files in `library/<series>/` are picked up by themselves.
Saving hand fits, names, actions and favorites only works on the claude.ai version of the page, not this local copy.

## Import
One page for everything that goes in. Choose a folder (one chapter, one series or a whole collection) and `app/collect.py` finds every series and chapter, leaves out what is already in the library and other versions of the same chapter, and shows a plan before adding anything. Clean .cbz files are cloned, so they take almost no extra space. If names look wrong, copy a short question for any AI and paste its answer back.

Then pick where to find the poses: this Mac (free) or a rented Modal graphics card (`app/cloud.py` follows it, `code/cloud_scan.py` runs there). The page shows time and cost first, stops at your dollar limit, and asks before anything is scanned twice. The table `work` in app.db notes where each chapter was scanned and how long it took. Measured on 28 December 2026: 136 pages in 134 seconds, card 89% busy, about $0.83 for 1,000 pages with start-up.

### If the Mac crashes, sleeps or loses its connection
**Cloud scan:** it runs on Modal's side, so it goes on and stops by itself at your limit (or after 24 hours). Open the app again: it reconnects and brings back what was finished meanwhile. The Import page shows how far it is. Closing the app doesn't stop the scan; the Stop button does. While chapters are still being sent, the Mac must stay on.

**Scan on this Mac:** open the app again. It carries on with the chapter it was reading.

By hand, from this folder: `MODAL_ENVIRONMENT=manga-gpu uv run --no-sync --with modal python code/cloud_follow.py` reconnects (`cache/cloud/job.json` remembers the scan), and [modal.com/apps](https://modal.com/apps) shows what is running and costing money.

Scanning on this Mac waits when less than 4 GB of disk is free or macOS reports that memory is very short.

Send library to the cloud (`code/cloud_send.py`) only uploads, a few chapters at a time, and carries on where it stopped. Estimates learn from every finished chapter: a mean and a standard deviation for each place and speed, and a series with scans of its own gets its own number.

Scanning here can be Full or Quiet, at any time, only while nobody uses the Mac, or at night. Quiet asks macOS to run it on the efficiency cores and rests between poses. `app/gpu.py` tests whether this computer's graphics chip helps, model by model, and `cache/gpu.json` keeps the answer. It stops a model that takes more than 40% of the memory, and only tries the 3D model on Macs with 32 GB or more: on a 16 GB Mac it took 15 GB, and macOS restarted.

## Characters
CCIP (a model that runs here) decides which figures are the same character. It doesn't know names: you type them, or an AI looks them up from a numbered picture. A name belongs to the character, so new chapters pick it up, and names stay when chapters are scanned again. Figures you move by hand are remembered in the table `pin` in app.db and never changed by the app.

## Center shapes
Four families with four variations each, all in `app/ui/shapes.js`: Circles (Mixed, Ovals, Sunflower, Orbits), Panels (Slanted, Straight, Action, Focus), Spiral (Shell, Twin, Galaxy, Maze) and Columns (Slanted cuts, Straight, Leaning, Globe).

## Trying a bigger model on a rented graphics card
Uses [Modal](https://modal.com). No Docker needed: `code/gpu_test.py` describes the container and Modal builds it.

    uv run --no-sync --with modal modal setup                          # once, signs you in
    uv run --no-sync --with modal modal run code/gpu_test.py::main     # the test, results in results/gpu_test.png and .json
    uv run --no-sync --with modal modal run code/gpu_test.py::speed    # compares three cards and six settings, about $0.25

Result, December 2026: SDPose put 85% of joints in the right place, DWPose 80%, on 232 figures. Search picked the closer pose 84% of the time instead of 81% on the random figures. Both commands stop by themselves; neither can cost more than about $0.55.

## Storage plan for thousands of files
Originals are never changed. Everything else can be rebuilt from them.

    library/<series>/<chapter>.cbz              the files as you got them
    cache/thumbs/<first 2 of id>/<id>.webp     small crops, made the first time a figure is shown; safe to delete
    mangaposer.db                              SQLite: series, volume, page, panel, figure, joints, tags, your corrections
    index/poses.npy                            33 numbers per figure, loaded into memory for search

Pages are read straight out of the .cbz, so nothing is unpacked or stored twice. The database keeps a content hash per page to skip duplicates.
Edits made on the claude.ai page are stored there; they are not copied into `mangaposer.db` yet.

## Saving your names
The databases are not on GitHub. Double-click `save_data.command` to save them into a second, private git (`.git-data`) that has no GitHub address. Use it after naming or scanning.
