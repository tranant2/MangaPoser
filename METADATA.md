# Everything that is stored

One database file: `mangaposer.db`. Open the `figure_card` view first: it shows one line per figure with everything joined.

## The minimal pose description
![A figure with its 13 joints and the 3D body read from it](docs/steps.webp)

*Drawing: Balloon Dream, [OpenMantra](https://github.com/mantra-inc/open-mantra-dataset), CC BY-NC 4.0, lines added.*

Tested on this Mac with `code/minimal_pose.py` (results in `results/minimal_pose.csv`).

| Keep | Values | Why it can't go |
|---|---|---|
| Facing | 1 angle, 0-360 | without it, front and back views can't be told apart |
| Upper arms, forearms, thighs | direction on the page + depth, for each of 6 limbs = 12 | these carry the visible shape of the pose |
| **Core total** | **13 values** | right pose first 79% of the time, in the first ten 97% |
| Shins | direction + depth, 2 limbs = 4 | first place rises to 96% |
| Torso, head | direction + depth = 4 | little effect in the test, but needed for lying, bending and floating figures |
| **Full total** | **21 values** | enough to redraw the pose |

Also needed: which parts are visible (missing is not the same as straight), and which side is the character's own right.
Depth can be coarse: toward / flat / away is enough. Directions should stay exact or at least 16 steps; 8 steps loses too much.
Not covered: hands, fingers, feet, where the face looks, what is being held, two people touching.

The database stores this as 13 joints + facing + depth tags. The 21 values are worked out from those, so nothing is stored twice.

## Stored for every pose reading (`pose`)
| Field | Meaning |
|---|---|
| figure_id | which figure |
| source | who read it: `ai by eye`, `dwpose_l`, `sam3d_body` (final model), `mediapipe_heavy`, `movenet_thunder` (old). Several readings of one figure can sit side by side |
| joints | 13 points in page pixels: head, and right/left shoulder, elbow, wrist, hip, knee, ankle. Empty = not visible |
| facing | 0 toward the reader, 90 toward the right edge of the page, 180 back view, 270 toward the left edge |
| depth | per part (`T` torso; `UR UL` upper arms; `FR FL` forearms; `TR TL` thighs; `SR SL` shins): degrees toward (+) or away (-) from the reader. `a:b` = hidden limb, page angle and depth |
| stance | standing, sitting, on the floor, running |
| arms | down, front, raised, crossed, back |
| parts3d | from the final model: 3D direction (right, down, toward you) of torso, chest, head, upper arms, forearms, thighs, shins. Filled when the library is read |
| joint_conf | how sure DWPose is of each joint, 0 to 1. Filled when the library is read |
| created | when |

`stance` and `arms` are for filtering only; the matcher doesn't use them.

What a model read (`dwpose_l`, `sdpose`, `sam3d_body`) is kept as small binary numbers, exactly as precise as before: `joints` in tenths of a pixel, `joint_conf` in hundredths, `parts3d` in thousandths. What a person or the AI by eye entered stays readable text. `app/store.py` packs and unpacks all of it and describes the format.

The table `news` in both databases lists figures that changed, so the search only reads those again. It fills itself.

## Figure (`figure`)
page, panel number, box (x0 y0 x1 y1) used for the live crop, detector and its confidence, character, crop (bust, waist up, knees up, full body), action, favorite, note, who filled in the text fields.

`pose_chance` (added when the library is read): how likely the figure shows a readable pose; below 0.3 it is skipped in 3D. A minus sign means a background character: the box stays so the page isn't scanned twice, but its poses are taken out (kept in `app.db`, table `aside`, so the character can be turned back on).

## Character (`character`)
name, also called, series, who they are, how to spot them, confirmed (0 = the AI's reading, 1 = checked by you).

## Page (`page`), volume, series
- Page: file, page number, width, height, panel boxes, fingerprint (sha256) to catch duplicates. For your files the path looks like `library/.../Ch. 1.cbz::page.webp`, so pages are read straight from the .cbz.
- Volume: series, number, chapter, title, file.
- Series: folder name, English title, artist.

`page_read`: which pages are finished, with which model, and when. This is what lets reading pause and carry on.

## Kept by the claude.ai page, not in this database yet
- Your hand fits: 13 joints, which are visible, 11 depth tags, turn angle, time.
- Your edits: character, action, favorite, time.

## Not stored yet, worth adding
Face direction, objects held, who touches whom, camera height (from above or below), expression, clothing, speech text, your own tags.
