# What each method does

Finding a pose takes three steps: find the figures on a page, read each figure's joints, compare poses.

![One drawing in four steps: a box around the figure, 13 joints, the fitted 3D body, and that body turned to another side](docs/steps.webp)

Orange is the character's own right side, blue the left. Drawing from *Balloon Dream*, [OpenMantra](https://github.com/mantra-inc/open-mantra-dataset), CC BY-NC 4.0, lines added.

## 1. Find figures and characters
- **Manga109 YOLO** (2023): looks at the page once and draws boxes around bodies, faces, panels and text. Trained on manga.
- **CCIP** (2023): turns a character into a list of numbers so that two drawings of the same character land close together.

## 2. Read the joints
- **MediaPipe** (2020) and **MoveNet** (2021): fast readers trained on photos of people. Drawn proportions confuse them.
- **DWPose** (2023): a larger reader, trained by copying an even larger one. Best on manga here.

## 3. Compare poses
- **2022 paper**: measures the distance between every pair of joints. Ignores direction, so it can't tell front from back or left from right.
- **Round 1 matcher**: compares the angle of each limb on the page, plus facing. Big body parts count most.
- **3D body fit** (idea from 2016): bends a simple 3D mannequin until its joints land on the drawn ones, then compares mannequins.
- **3D library lookup** (idea from 2017): keeps many random 3D poses, finds the ones whose shadow looks like the drawing, and borrows their depth.
- **Neural network** (idea from 2017): a small network that saw 240,000 made-up 3D poses and guesses depth from flat joints.
- **3D + round 1**: averages the two kinds of comparison. Best without help.
- **+ depth tags**: the same, but someone (you or an AI looking at the picture) says whether each limb points toward, flat or away. Best overall.

## The final model (December 2026)
1. **Manga109 YOLO** finds figures, faces and panels.
2. **DWPose** marks the joints.
3. **Close-up check**: skips figures with no readable pose. In a test on 200 random figures it kept 93% of real poses and skipped 69% of the rest.
4. **SAM 3D Body** (Meta, CVPR 2026) looks at the drawing itself and builds a full 3D body, so it can tell whether an arm points at you. Its virtual camera points at the figure, not at the middle of the page: every manga panel has a camera of its own.
5. **Matching**: 65% 3D directions from SAM 3D Body, 35% the round 1 matcher (the Compare slider changes this).

Match percentage: 100% = same pose, 0% = no closer than two random figures. Of pairs scoring 80% or more, 68% were among the closest tenth by eye; at 50-60% it was 25%.
Tried and left out because they did not help: reading each figure twice (mirrored), fixing swapped left and right, averaging joints from both readers.

### 3D settings, tested December 29
Chosen on the first 232 hand-read figures, then checked on 78 new ones from 41 other series that played no part in choosing.

| | 232 figures | 78 new figures |
|---|---|---|
| Search picks the closer pose, before | 85.7% | 89.2% |
| Search picks the closer pose, now | 86.9% | 90.1% |
| Facing off by more than 45°, before | 12.1% | 11.5% |
| Facing off by more than 45°, now | 9.9% | 7.7% |

On the 78 alone the first gain is within chance; the 3D bodies by themselves are clearly better on both sets.
Did not help: figure outlines (SAM 2), a wider frame, softening the dots, whitening the surroundings, and reading each figure several times and keeping the best.
The model runs in two halves in the cloud, the first in half precision: same bodies to within a fraction of a degree.

## With a rented graphics card
The cloud scan also runs **SDPose** (2025), which is too heavy for a laptop. On 232 figures it put 85% of joints in the right place, DWPose 80%; on 78 figures from 41 other series 89% and 81%. On the random figures, search then picked the closer pose 84% of the time instead of 81%. Since 29 December 2026 it reads the figures at 576 x 768 instead of 768 x 1024: 84% and 90% on the same two sets, a difference within chance, in half the time (0.12 instead of 0.25 seconds a figure).

## Who is who
CCIP groups drawings that look alike, but it mixes up characters who look alike, such as twins and brothers. Names were therefore checked drawing by drawing, and names set by hand are never changed by a later scan.
