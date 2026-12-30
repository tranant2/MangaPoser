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

The chosen picture stands in the middle and the closest poses lie around it, further away the less they match. The wall fills the window and goes on: drag, scroll or zoom out, and more poses come in at the edge while the ones you see stay where they are. **Fit** shows as much as is still readable. Select any picture to find poses like it.

- **Shapes** (left side, below the pages): Circles, Panels, Columns and Hexagons. Selecting one uses it at once and shows its variations beside it. On a phone: the Shape button at the top.
- **Common poses** (side tab): the poses your library holds most of, with how many there are of each. Select one to start from it. The row at the bottom holds the top ones too; a small library shows seven drawn poses there instead.
- **Click a pose** to see it larger in a small window, next to the other poses: Mirror, favorite, or open its page. Click another pose and the window shows that one. Drag it by its top, change its size at the corner; it stays where you put it. Esc or a second click on the pose closes it. **Shift-click** it to move it to the middle and find poses like it, at the same zoom. On a phone, tap it, then *Find poses like this*. Keyboard: Enter and Shift+Enter.
- **Match colors**: dark green 75% and up, green 55%, yellow 35%, grey below. The number compares poses only.
- **Tune** (side tab): sliders for the ranking: arms, legs, torso and head, facing, page lines or 3D body, character, variety.
- **Just trying** (first in the Library): a mix of pages from every series, other drawing styles and hard poses, sorted by how well the scan went. Cleared when the app closes. Add your own pictures to `sources/styles/`.
- **Light or Dark** (left side): follows your computer until you choose.
- **Side tabs** on the right hold the options and how a figure was scanned.
- **Library**: one cover per series. Inside: its main characters and chapters. Ring: dashed = not scanned, filling = in progress, tick = scanned. Select a dashed ring to scan that chapter, or *Select chapters* to scan some of them, here or in the cloud (Shift-click takes everything in between). At the top: search, sorting, and filters (not scanned, partly scanned, 3D missing, scanned, better joints possible, in line, poses not used). Filters work together: inside one group (how far it is scanned) any of them will do, and every group has to fit. *Select series* takes several at once (Shift-click takes everything in between), to use or leave out their poses, or to scan them.
- **Series you don't want poses from**: select the eye on a cover in the Library. The series stays there and can still be scanned, but its poses don't show up on the wall, in searches, common poses or Check. Select the eye again to bring them back. For many at once: *Select series*, then *Don't use their poses*.
- **Main characters**: only their poses are kept. The app picks whoever is in at least 3% of a series' poses (nobody is left out until there are 40). Select a face to turn someone on or off; nothing needs scanning again.
- **Add**: *Just try it* (cleared when the app closes), or *Add to library*, with or without scanning. Each file becomes `library/<series>/Ch. N.cbz` and is checked for copies. Originals are only read.
- **Check**: *Body fit*: select the parts that are off, once for a little, twice for wrong. *Closer pose*: pick which of two poses is closer. Answers are kept in `app.db`.
- **Stats**: your cloud accounts and a plot of the money used, by hour, day, week or month (with a table, and a CSV file); which computer or card scanned what, how fast and at what cost; *Test this computer*; what each model does, its accuracy, memory and speed.
- **Steps and models** (in Import): what a scan does. On this Mac: figures and joints (Manga109 YOLO, DWPose, and a second finder for covers), characters (CCIP) and 3D bodies (SAM 3D Body); each can be left out and done later. In the cloud: which model reads the joints, and where the 3D bodies are fitted.
- **The circle** is the chapter being scanned: blue for figures and joints, orange for characters, purple for 3D bodies. Each arc is as long as that step usually takes.
- **Queue** (in Scanning): what comes next, by series. Select a series to see its chapters. The arrow scans it next, × takes it out.
- **Scanning** (side tab, or the ring at the bottom left): what the scan does now, what is next in line, Pause, speed and time of day. What you choose to scan goes to the front of the line. If a paused line still holds other chapters, the app asks before it starts those too.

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

Then pick where to find the poses: this Mac (free) or a rented graphics card at Modal or Runpod (`app/cloud.py` follows it; `code/scan_core.py` does the work at both, started by `code/cloud_scan.py` or `code/runpod_scan.py`). The page shows time and cost first, stops at your dollar limit, and asks before anything is scanned twice. 

**Improving finished chapters:** a chapter can be scanned again as long as something can get better: more exact joints (DWPose, then SDPose, then SDPose with larger pictures) or 3D bodies that are missing. A less exact model never replaces a better one, and this Mac never replaces what the cloud did. Series with nothing new take their finished chapters by themselves; for the others tick *Also improve chapters already scanned*. The app says what it costs before it starts. *Larger pictures possible* under *Done* means normal SDPose has read everything. Such a chapter is never scanned again with normal SDPose. Scanning it with larger pictures hardly helps, and the app warns about that first. `code/test_choices.py` tests these rules.

**Which chapters:** *Chapters* next to a series opens its list, to scan only some of them. The filters are the same as in the Library.

**Duplicates:** before a scan starts, the app looks for chapters that would be scanned twice: the same pages under another name (at least 8 of 10), or two files of the same chapter in one series, like "Ch. 5" and "Vol. 1 Ch. 5". It says which, and offers to skip them. A chapter that is in a cloud scan can't be put into a second one.

**Several scans at once:** each cloud scan has its own card, model and limit, so you can start another one while the first runs: up to 5 at Modal and 1 at Runpod, next to this Mac. Modal's free plan has 10 cards (December 2026), but its storage should not have more than five machines writing to it. Runpod has one endpoint with one card and one storage. All scans at Modal share the same chapters, models and results there; each chapter has one result file. A scan can wait until Modal has a free card of that kind; the page says so, and waiting costs nothing. The scan that is furthest is shown first. Several at once are faster, not cheaper: every start costs a few cents. `code/test_many.py` tries this with pretend scans, free.

**Cards and models:** each one shows time and price for what you selected. *Advanced* has more of them, which can cost more for practically the same results.

The table `work` in app.db notes which machine scanned each chapter, how long each step took, and its pages, figures and poses; the table `machine` describes the machines. 

**3D bodies on this Mac:** a cloud scan can read only the joints. That is about 20% cheaper (worked out, not measured), and this Mac then fits the 3D bodies, by its scan settings (about 1.2 seconds each on an M4). A pose can be found once its body is done. If the chapter had bodies already, they stay until then.

Measured on 28 December 2026: 136 pages in 134 seconds, card 89% busy, about $0.83 for 1,000 pages with start-up.

### If the Mac crashes, sleeps or loses its connection
**Cloud scan:** it runs at Modal or Runpod, so it goes on and stops by itself at your limit (or after 24 hours; at Runpod that is for each part). Open the app again: it reconnects and brings back what was finished meanwhile. The Import page shows how far it is. Closing the app doesn't stop the scan; the Stop button does. While chapters are still being sent, the Mac must stay on. At Runpod a very large scan is sent in parts of up to 4 GB, so there the Mac must stay on until the last part is sent.

**Scan on this Mac:** open the app again. It carries on with the chapter it was reading.

By hand, from this folder: `MODAL_ENVIRONMENT=manga-gpu uv run --no-sync --with modal python code/cloud_follow.py` reconnects (`cache/cloud/job.json` remembers the scan), and [modal.com/apps](https://modal.com/apps) shows what is running and costing money.

Scanning on this Mac waits when less than 4 GB of disk is free or macOS reports that memory is very short.

Send library to the cloud (`code/cloud_send.py`) only uploads, a few chapters at a time, and carries on where it stopped. Estimates learn from every finished chapter: a mean and a standard deviation (the ±) for each card and joint model, and a series with scans of its own gets its own number. Where nothing was timed yet, they are worked out from tests, and the page says so. Every timed scan stays in the table `history` of `app.db`, also when the chapter is scanned again.

The money plot shows what Modal and Runpod really charged, hour by hour, from their own bills. The app asks about every ten minutes while you look, and keeps it in the table `spend`, because Modal only looks a month back. Open the app at least once a month, or Modal's part has a gap.

### Speed and time of day
The Scanning tab at the side shows only what is being scanned, here and in the cloud, and what waits. While this Mac scans, speed and time can be changed there; before that, in Import under *Steps, models and speed*. Speed is Full or Quiet; when is any time, while you're away (after 5 minutes without mouse or keyboard) or night (23:00 to 7:00). Changes work in the middle of a scan: it finishes the page or pose it is on, saves it, then goes on the new way. Pause keeps the line; Continue picks it up. Quiet asks macOS to run it on the efficiency cores and rests between poses. It waits while a MacBook runs on battery or is too hot.

The Mac is kept awake (`caffeinate -i`) while it scans, at every speed, and while it waits for the night or for you to leave, as long as it has power. It may sleep when paused. A closed lid on battery always puts a MacBook to sleep; the scan goes on when you open it.

### Test this computer
In Stats. It times ten pages, spread over your library, step by step, and says how long the rest would take here and in the cloud. It writes nothing into your library. If there are many 3D bodies it times up to 12 of them and works out the rest. It needs 6 GB of free disk and 4.5 GB of free memory, and doesn't run next to a scan.

It also tests whether the graphics chip helps (`app/gpu.py`), model by model, and `cache/gpu.json` keeps the answer for this computer. It stops a model that takes more than 40% of the memory, and only tries the 3D model on Macs with 32 GB or more: on a 16 GB Mac it took 15 GB, and macOS restarted.

### Moving to another Mac
1. On the old Mac: start this version of the app once, so its scans are noted under its name. Pause the scan, let a cloud scan finish, then close the app (Ctrl+C in Terminal).
2. Copy the whole MangaPoser folder, for example with AirDrop or a disk. Keep the old one until the new one works.
3. On the new Mac: install [uv](https://docs.astral.sh/uv/), delete the hidden folder `.venv` in the copy (Cmd+Shift+. shows it), then double-click `start.command`. It installs what it needs.
4. Open Stats and press *Test this computer*. The new Mac gets a row of its own, and the graphics chip is tested again: the old Mac's answer is never used.

Scan on one Mac at a time. The two copies don't sync, so go on with only one of them.

## Characters
CCIP (a model that runs here) decides which figures are the same character. It doesn't know names: you type them, or an AI looks them up from a numbered picture. A name belongs to the character, so new chapters pick it up, and names stay when chapters are scanned again. Figures you move by hand are remembered in the table `pin` in app.db and never changed by the app.

## Shapes
All in `app/ui/shapes.js`: Circles (Mixed), Panels (Slanted, Action, Focus), Columns (Cut, Plain, Leaning) and Hexagons (Even, Big middle, Broken). Each hands out one outline at a time, nearest the middle first, and never moves one again, so the wall can grow without end. The outer edge is made of whole pieces. Only what is near the window is painted, in square blocks like a map, and only those pictures are fetched.

## Runpod
Set it up once, in Terminal, in the app's folder:

    uv run --no-sync --with "runpod>=2.5" rp login                       # opens your browser and saves the key
    uv run --no-sync --with "runpod>=2.5" python code/runpod_setup.py    # asks for the S3 key (Runpod settings, S3 API keys) without showing it
    uv run --no-sync --with "runpod>=2.5" rp flash deploy code/runpod_app.py --python-version 3.12      # puts the scanner there. Again after changing scan_core.py or models.py

The scanner costs nothing while it has no work. For each scan the app makes 10 GB of storage (about 3 cents a day), sends the chapters, and removes each one when its result is here. At the end it deletes the storage, but only once every finished result has arrived. If that fails, the Import page says so and has a button for it. By hand: `uv run --no-sync --with boto3 python code/runpod_scan.py clean`.

To remove the scanner itself: `uv run --no-sync --with "runpod>=2.5" rp flash undeploy --app manga-scan --env default --yes`.

`code/runpod_bench.py` compares cards on pages that Modal has scanned before; the answers are in `results/runpod_bench*.json`. `code/test_runpod.py` tries the whole scan against a pretend Runpod, free.

## Two computers
Cloud results travel between your computers through your own Modal storage (`code/cloud_share.py`, `share` in `app/cloud.py`). It costs no card time. Connect the same Modal account on both. The app looks when it opens, every ten minutes, and right after a scan. The Import page says what arrived.

- Results of Runpod scans are copied there too, by the computer that started the scan. Modal's are there already. Scans made on a Mac are not shared yet.
- How long every scan took travels the same way (`/stats`), so all your computers estimate from the same numbers. No names of series or chapters are in it, and each scan counts once.
- The manga itself doesn't travel. A result waits until the chapter is imported. File names may differ: the pages have to be the very same pictures.
- A chapter that was read on a computer before keeps the results it has there, unless the new ones are better (more exact joints, or 3D bodies that were missing). Names, favorites and corrections stay on each computer.
- Don't scan the same chapter from two computers at once: you would pay twice.

`code/test_share.py` tries all this with two pretend computers, free.

## Common poses
`app/common.py` looks for the pose with the most others nearly the same as it, takes that group out, and looks again. Nearly the same means: within 0.12 on the 3D distance that search uses (two random poses are about 0.39 apart), mirrored or not, and no visible arm or leg off by more than 45 degrees. Weak fits and close-ups are left out, figures with and without visible legs are counted apart, and a pose that is like no group is in no group. The groups come from a fixed sample of 3,000, then every pose is counted. The answer is kept in `cache/common.json` and counted again, in the background, once the number of poses has changed by a tenth.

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
