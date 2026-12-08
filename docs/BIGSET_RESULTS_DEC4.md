# Big drawing set speed, December 4, 2026 (plan item 8)

`python tools/bigset.py 1000` on a synthetic 1,000-sheet, 36 x 24 in vector set
(80 MB, about 4,000 line segments, hatching, door swings and 60 room tags per
sheet). Measured in a 4-core Linux cloud machine with the offscreen Qt
platform, so the times are for comparing before and after, not a Windows PC.
These are not real drawings, and Bluebeam and Acrobat were not timed on the
same file.

| Step | Before | After |
| --- | --- | --- |
| Open the file (engine) | 0.0 s | 0.0 s |
| Open in QuantiSheet, window ready | 0.5 s | 0.4 s |
| Go to a sheet and paint it, average | 4.5 ms | 4.1 ms |
| Page preview at 2,200 px, median | 55 ms | 53 ms |
| 512 px tile at 600 % zoom, median | 5.3 ms | 5.2 ms |
| Zoom to 600 % and pan, per screen | 1.9 ms | 1.9 ms |
| Search one word on all 1,000 sheets | 3.0 s | 2.9 s |
| **Read sheet numbers and titles of all 1,000 sheets** | **9.4 s** | **4.0 s** |

## What changed

Reading sheet numbers (`sheets.scan`, used by drawing sets, sheet bookmarks and
Auto Scale) built each page's text three times: once for words, once for
lines and once more for the title block. It now builds it once per page and
shares it. The results are identical on all 1,000 sheets.
`tests/test_sheet_scan_speed_dec4.py` checks that one text page is made per
sheet.

## Not changed

- **Search (2.9 s for 1,000 sheets).** The Find bar already searches big
  documents in the background and shows the first match as soon as it's found.
  A text cache would make repeat searches faster, but it would need to know
  when a page's text was edited, so it is left for later.
- **Next:** time Bluebeam and Acrobat on the same file on Jon's PC with
  `tools/perf_gate.py`, then publish the side-by-side numbers.
