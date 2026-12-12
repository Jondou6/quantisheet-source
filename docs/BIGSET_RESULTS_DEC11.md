# Takeoff on a big, marked-up set, December 11, 2026 (Bluebeam gap: large sets)

`python tools/bigtakeoff.py 200` and `400`: synthetic 36 x 24 in vector sheets
(tools/bigset.py's), each with a scale and 25 takeoff measurements (lengths,
areas, counts in six items). Measured in a 4-core Linux cloud machine with the
offscreen Qt platform, so the times are for before/after, not a Windows PC.
Made-up drawings only; Bluebeam was not timed on the same file.

`tools/bigset.py 800` (an 800-sheet set with no takeoff) was already quick:
open 1.0 s, jump to a sheet and draw it 47 ms, zoom/pan 5 ms a screen, Find on
all 800 sheets 1.4 s in the background. The slow part was takeoff on a job that
already had a lot of it.

| 200 sheets, 5,000 measurements | Before | After |
| --- | --- | --- |
| Take off a length (2 clicks + finish) | 3.4 s | 0.7 s |
| Take off an area | 4.0 s | 0.5 s |
| Count one more symbol | 4.1 s | 0.5 s |
| Takeoff panel refresh | 2.9 s | 0.36 s |
| Open the Markups List | 1.4 s | 0.2 s |

400 sheets, 10,000 measurements, after: count one more 0.7 s, area 0.9 s,
Takeoff panel 0.8 s, Markups List 0.4 s.

## What changed

- `annotate.takeoff_items` read every markup in the file, and each takeoff
  click called it three times. Everything it works out is per sheet, so each
  sheet's items are now kept with a fingerprint of the sheet (its page object
  and every markup's dictionary) and read again only when that fingerprint
  changes. Changes made any way (an op, a key written straight into a markup,
  an undo) change the fingerprint; there is no edit counter to trust.
- After a job opens, the takeoff (and the Takeoff panel's sheet names and
  colours) is read ahead a few sheets at a time while the app is idle.
- The Takeoff panel keeps each sheet's markup colours the same way.
- The status bar's job total is read once per edit.

## Still linear

Checking the fingerprints costs about 20 ms per 1,000 measurements, so a click
on a 10,000-measurement job is still around 0.7 s here. Next step if real jobs
need it: have edits say which sheets they touched, so only those are checked.
