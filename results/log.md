<!-- claude-science-folder-record: Claude Science rewrites this file after each cell until you edit it; keep your own notes in another file -->
# Claude Science log

What Claude ran in this folder and what those runs asked of Claude Science, oldest first, written by Claude Science from its records. `notebook.ipynb` beside this file holds the cells themselves with their outputs; the cell numbers here are the notebook's.
Environment prj-p-eegtnqjhrjh6-py: not built: Claude saw no package request succeed in this conversation; Python cells ran on the compute service's own Python.
Not recorded: which of your files a cell opened, and the conversation itself.
Not listed: a cell that was refused outright, such as one in a language that this machine does not have.
Opening `notebook.ipynb` in JupyterLab, or following a link or path in it or in this file, can run code that a cell wrote, as you; a copy in an empty folder that cells do not write, with JupyterLab started there, lowers that risk and does not end it.

## Conversation 1 · 2026-12-28

```text
14:38  cell 1 · Python · 6.0 s — Validate the benchmark: pose generators, 3D answers and scoring
14:39  cell 2 · Python · 5 min 3 s — Run the first set of algorithms on synthetic and real manga figures
14:41  cell 3 · Python · failed after 0.6 s — Verify the DOIs of the papers behind the methods
       NetworkRefused: Crossref search isn't reachable from this chat: the network refused api.crossref.org ('Tunnel connect…
14:45  cell 4 · Python · failed after 3.5 s — Train the small neural network on random 3D bodies
       InvalidParameterError: The 'loss' parameter of MLPRegressor must be a str among {'poisson', 'squared_error'}. Got (38…
14:45  cell 5 · Python · 1 min 56 s — Cache 3D estimates, then compare raw 3D against 'keep drawn direction, borrow depth'
14:51  cell 6 · Python · 1 min 24 s — Train the small neural network on random 3D bodies (setup fixed)
14:51  cell 7 · Python · 0.0 s — Which body part does each method get wrong?
14:56  cell 8 · Python · 4.5 s — Compare network, shrunken depth and combinations on development data only
14:56  cell 9 · Python · 2 min 12 s — Final exam: 34 unseen manga figures and a fresh synthetic set, with uncertainty
       wrote results/pose_benchmark_results.csv
15:00  cell 10 · Python · 4.7 s — Test adding coarse toward/flat/away tags per limb, with realistic tagging mistakes
       wrote results/pose_depth_tag_results.csv
15:00  cell 11 · Python · 8.4 s — Check the packaged matcher reproduces the results, and export rankings for the page
15:00  cell 12 · Python · 0.1 s — Prefer figures that show the same body parts, and re-export rankings
15:01  cell 13 · Python · 0.0 s — Export the tested rankings, without the rejected tweak
15:01  cell 14 · Python · 16 s — Re-score all methods when results must show the same body parts as the query
       wrote results/pose_same_parts_results.csv
15:01  cell 15 · Python · 33 s — Ablation: depth tags with and without the 3D model
15:10  cell 16 · Python · 0.0 s — Compute intervals per method and export check values for the page
       (the kernel had been replaced before this cell: earlier variables were gone)
15:10  cell 17 · Python · 3.0 s — Rebuild the manga scores with intervals, and check them against the saved table
15:10  cell 18 · Python · 0.7 s — Draw the results chart
       wrote results/pose_results.png
15:12  cell 19 · Python · 0.0 s — Print the score components for one mismatched pair
15:13  cell 20 · Python · 0.0 s — Correct the tags-only method, rescore it, and redraw the chart
15:13  cell 21 · Python · 0.3 s — Redraw the results chart with the corrected row
       wrote results/pose_results.png
15:14  cell 22 · Python · 1.7 s — Draw example fits from every model on the same five figures
       wrote results/pose_fit_examples.png
15:14  cell 23 · Python · 1.0 s — Tidy and save the example-fits figure
       wrote results/pose_fit_examples.png
```

<!--
These last lines are Claude Science's own, so that Vim and Neovim
take no words of this log for their settings.
-->
