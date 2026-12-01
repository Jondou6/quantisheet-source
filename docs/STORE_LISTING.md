# Microsoft Store listing: what to paste (Dec 1)

For Jon, in Partner Center: QuantiSheet > Store listings > English (United
States). Store users are on **1.1.33**; everything below is new to them.
Partner Center itself needs Jon's sign-in; nothing here is submitted.

Rules kept: no other company's product names, no prices, no real job
names. The Store copy differs from the setup copy in three ways, so the
text below does not promise them: it is updated by the Store (no update
check of its own), the browser add-on reaches it through the browser's
downloads (not its direct line), and it does not add the QuantiSheet
printer by itself.

## What's new in this version (limit 1,500 characters)

```
Plans that arrive by email open with a drag:
- Drag a PDF attachment, or a whole email, out of Outlook onto QuantiSheet - classic or new Outlook.
- Open or drop a saved email (.eml or .msg) and the PDFs attached to it open.
- Drop a zipped bid set (.zip) and the PDFs inside open in sheet order.
- Drop a folder and it becomes the project folder.
- Open several files at once from File Explorer.

Pages:
- Drag page thumbnails to put pages in a new order, in the Pages panel and in Organize Pages. Select several to move them together; one Ctrl+Z undoes it.
- Scales, takeoff and files attached to the PDF stay with their pages through any page change.

Takeoff and scales:
- OCR, AI Takeoff and Auto Scale read scanned and civil sheets about twice as fast.
- Auto Scale reports a sheet whose details all say SCALE: NONE as not to scale.

Works with the Open in QuantiSheet browser add-on: open a PDF from the web, or start a takeoff in the browser and finish it here.

Plus many fixes, an updated Privacy page and Terms of Service, and a clickable contents page in the Features and How-To Guide.
```

## Screenshots (1920 x 1080, made-up practice plan only)

Made with `python tools/store_shots.py OUT_DIR` (no real drawings, no
prices). In Partner Center the first one is shown first.

1. `1-takeoff.png` - floor plan with lengths, areas and counts; takeoff
   list and quantities. Caption: *Measure lengths, areas and counts at the
   drawing's own scale.*
2. `4-plumbing.png` - pipe runs on the plumbing sheet. Caption: *Every
   item keeps its own color across the whole plan set.*
3. `2-pages.png` - Organize Pages. Caption: *Drag pages into order; the
   takeoff stays with each page.*
4. `3-start.png` - the start page. Caption: *Plans from email, a folder
   or a zipped set open with a drag.*

## Package

The newest Store package is in `release\msix\QuantiSheet-<version>.msix`
(identity JonDougherty.QuantiSheet, Store ID 9MZM8WD6CS7W). Upload it on
the submission's Packages page, paste the text above, add the
screenshots, and submit for certification.
