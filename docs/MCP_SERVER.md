# QuantiSheet for AI assistants (MCP server)

Plan item 7, part 1 (December 6, 2026). Cloud AI and other assistants that
speak the Model Context Protocol (MCP) can read your drawings, markups,
takeoff quantities and price database through QuantiSheet. It is off
until you add it to an assistant, it runs only while the assistant is
open, and it never changes a file unless you switch changes on (see
"Let the assistant make changes" below; December 10, 2026).

## Connect an AI app in one click (December 29, 2026)

Review > **Connect AI Apps** (also on the AI tab) does the setup below
for you. Gap 7 of the December AI takeoff videos: other takeoff programs
connect an AI app with a button, and let it work on the drawing that is
open.

- **Connect** beside the Cloud AI desktop app or the Preset B desktop
  app adds QuantiSheet to that app's own settings file and keeps
  everything else in it (a copy of the file as it was is kept beside it
  as `<file>.before-quantisheet`). Restart the app to load it.
  - Cloud AI desktop app: `mcpServers.quantisheet` in its JSON settings
    file, in its folder of `%APPDATA%` (Windows; also inside its
    Microsoft Store package's `LocalCache\Roaming` when that is
    installed), `~/Library/Application Support` (Mac) or `~/.config`
    (Linux). It also installs local servers from a bundle file; the JSON
    file is used here because it can point at the installed QuantiSheet.
  - Preset B desktop app: an `[mcp_servers.quantisheet]` table (command,
    args, `startup_timeout_sec = 60`, `tool_timeout_sec = 300`) in the
    TOML settings file it shares with its coding agent, in the home
    folder (or the folder its home environment variable names). Its own
    Settings > MCP servers screen shows the same entry. Its web version
    can't start a program on the PC, so this is the desktop app only.
- **Test Connection** starts QuantiSheet's server exactly as the app
  will, asks it for its tools and asks it what is open in QuantiSheet,
  and says what it found (Connect runs it too). It catches a wrong path,
  a folder that isn't there, or an IT policy before the person restarts
  the app.
- **Disconnect** takes the entry back out. **Copy the Setup** copies the
  name, command and arguments, and both layouts, for any other app.
- The command written is this QuantiSheet: the .exe; the AppImage file
  itself (not the folder it mounts at each start); the snap's command;
  for the Microsoft Store copy, Windows' app alias for it.
- Where QuantiSheet may not write another app's files (the Mac App
  Store and snap copies keep to their own files), Connect says so and
  Copy the Setup is the way.

## Work on the PDFs open in QuantiSheet (the live link)

With **Let AI apps work on the PDFs open here** ticked (Connect AI Apps),
the running QuantiSheet listens on a local pipe (a named pipe on Windows,
a socket file on Mac and Linux) that only the same user account can open,
and every request must carry a random ticket the window writes into the
per-user folder (`.quantisheet/ai_live`, readable by that user only). It
is not a network port. The new `open_pdfs` tool lists what is open, and
any tool called for an open PDF, or with no path at all (the PDF the
person is looking at), runs in the window:

- reads see the document as it is on screen, unsaved markups included;
- changes are made in the window the way Ask AI to Make Changes makes
  them: on screen at once, one step in Edit > Undo, logged in AI Changes
  with Undo This Change, measurements dashed and out of every total until
  accepted. They are saved to the file when the person saves;
- a PDF the person has open is allowed even outside the `--folder`
  folders: they chose to open it.

The status bar says when an AI app changed the open PDF. Untick the box
and the pipe closes.

## What the assistant can ask for

| Tool | What it returns |
|---|---|
| `open_pdfs` | The PDFs open in QuantiSheet now: path, pages, the page shown, which one the user is looking at, unsaved changes (with the live link on) |
| `pdf_info` | Pages, sheet sizes, title, how many markups and takeoff measurements |
| `search_text` | Every hit of a word or phrase, with the page and a snippet |
| `page_text` | The text of one page (cut at 20,000 characters) |
| `list_markups` | Each markup's page, kind, subject, comment, author and status; for a measurement, its kind, quantity and unit |
| `takeoff_quantities` | Measurements grouped by subject, kind and unit with totals; ones still waiting for review are listed apart and not totalled |
| `search_prices` | Price database items matching the words: unit, material, labor, equipment, subcontract |
| `find_text` | Where a word or phrase is on the pages (page and rectangle), for placing a markup |
| `page_lines` | One page's lines of text with their positions, the page size and its takeoff scale |

So you can ask, for example: "How many square feet of carpet are taken
off in C:\Jobs\Elm St\A-101.pdf, and what does the price database say
carpet tile costs?"

## Let the assistant make changes

Add `--allow-changes` to the arguments (after `mcp`) and the assistant
can also change your PDFs when you ask it to, in plain words: "Put a
cloud around every VERIFY IN FIELD on page 3 of C:\Jobs\Elm St\A-101.pdf
with the comment RFI needed", "Name every sheet from its title block",
"Set pages 2 to 9 to 1/4 inch scale", "Delete the notes marked
Completed".

| Tool | What it does |
|---|---|
| `make_changes` | Adds notes, text, clouds, rectangles, ellipses and highlights; draws length, area and count measurements; edits a markup's comment, subject, status or color; deletes markups; names sheets (a bookmark and page label each); sets takeoff scales; counts every tag (`count_label`) or every copy of a symbol (`count_like`) across the sheets; adds priced estimate lines (`add_estimate_line`), linked to a count so the quantity follows it, priced as given or from the price database (Dec 20). With `preview` it only checks and reports. |
| `list_changes` | What the AI has changed in a PDF, newest first |
| `undo_change` | Takes one of those changes back out of the file |

What keeps you in charge:

- **Off until you add the switch.** Without `--allow-changes` the three
  tools don't exist and nothing can be changed.
- **You can see it.** Everything the assistant adds carries its name as
  the author ("AI (Cloud AI)") in the Markups list. Review > **AI Changes
  (See and Undo)** in QuantiSheet lists every change to the open PDF:
  when, what you asked, and each change in words.
- **You can undo it.** Pick a change in AI Changes and press Undo This
  Change, or tell the assistant to undo it. What the AI added is always
  removed. A markup it edited or deleted is put back as it was unless
  someone changed that page's markups afterwards; then that part is left
  alone and the window says so.
- **Measurements wait for you.** A measurement the assistant draws is
  dashed with the AI badge and is in no total, estimate or export until
  you accept it (Takeoff > Check Takeoff), the same rule AI Takeoff
  follows. The assistant cannot accept its own measurements.
- **On the open PDF, in the window.** With the live link on (above) a
  change to a PDF that is open in QuantiSheet is made in the open
  window. Without it, that PDF is not changed by the assistant (the open
  window's next save would write over it): tick the box, close the PDF,
  or type the request in QuantiSheet itself: Review > **Ask AI to Make
  Changes**.
- The change is added to the end of the PDF when the file allows it, so
  earlier digital signatures are not rewritten (a signed PDF will still
  show it was changed after signing, as it would for any markup).
- The log is kept in your own QuantiSheet folder on this computer
  (`.quantisheet/ai_changes`), not in the PDF and not online. On another
  computer the markups still show the AI as their author, but the list
  and Undo are not there.
- It cannot edit the drawing itself (the text and lines of the page),
  delete or reorder pages, redact, sign, or touch the price database.

A desktop AI assistant with changes on:

```json
{
  "mcpServers": {
    "quantisheet": {
      "command": "C:\\Program Files\\QuantiSheet\\QuantiSheet.exe",
      "args": ["mcp", "--allow-changes", "--folder", "C:\\Jobs"]
    }
  }
}
```

# Ask AI to Make Changes, inside QuantiSheet

Review > **Ask AI to Make Changes** (also on the AI tab) does the same
from a typed request without a separate assistant. It uses the AI picked
in Review > AI Connection: the AI on this PC unless you chose Cloud AI or
another service. Type the request, press **Plan the Changes**, and
QuantiSheet lists what the AI proposes in words, each with a tick box;
anything it asked for that can't be done (a page that isn't there, words
that aren't on the page, a measurement on a page with no scale) is listed
with the reason. Nothing is changed until you press **Make These
Changes**. The ticked changes are one step in Edit > Undo, and are listed
in Review > AI Changes.

The AI is sent your request, the list of pages with the words in each
title block, and the page you are on: its text and its markups. With the
AI on this PC nothing leaves the computer; with Cloud AI or another online
service that text goes to that service, as the window says.

It works from the page's text, so it can place things on or around
words, name sheets from title blocks, set scales, and edit or delete
markups. It does not see the drawing's lines: it can't find a room's
outline by itself (AI Takeoff does that).

Not on the web, iPhone, iPad or Android version: those have no AI, and
no AI that sends pages to an online service will be added to them
(decided December 10, 2026).

## Add it to a desktop AI assistant by hand

Review > Connect AI Apps does this for two apps (above). Most desktop AI assistants that speak MCP keep their servers in a JSON
config file (look under their Settings for MCP or Developer). Add
QuantiSheet (change the folder to where your jobs are):

```json
{
  "mcpServers": {
    "quantisheet": {
      "command": "C:\\Program Files\\QuantiSheet\\QuantiSheet.exe",
      "args": ["mcp", "--folder", "C:\\Jobs"]
    }
  }
}
```

Restart the assistant. QuantiSheet's tools appear in a new chat.

## Add it to a command-line coding assistant

Give the assistant's "add MCP server" command this program and arguments:

```
"C:\Program Files\QuantiSheet\QuantiSheet.exe" mcp --folder C:\Jobs
```

From the source code, use `python quantisheet.py mcp --folder ...`
instead of the .exe.

## Add it to any other assistant

MCP is an open standard, so the server isn't tied to one company's
assistant. Any program that can start a "local" (also called "stdio")
MCP server can use QuantiSheet: desktop chat apps, coding assistants,
agent frameworks, or a company's own agent. Look in that program's
settings for MCP servers or tools and give it these three things:

| What it asks for | What to type |
|---|---|
| Name | `quantisheet` |
| Command | `C:\Program Files\QuantiSheet\QuantiSheet.exe` |
| Arguments | `mcp --folder C:\Jobs` (one `--folder` per job folder) |

Most programs that take a JSON file use the same layout as the Cloud AI
Desktop example above (`"mcpServers"`, `"command"`, `"args"`).

An assistant that only connects to MCP servers on the internet (a "remote"
or "URL" server) can't start QuantiSheet on your PC this way: the server
deliberately opens no network port. For those, use the other direction
below: QuantiSheet's own AI features with that service's key.

## Privacy and limits

- The server talks only over the pipe the assistant opened. It opens no
  network port, so nothing else on the network can reach it.
- `--folder` limits it to PDFs under that folder (repeat it for more
  folders). Without it, the assistant can read any PDF you could.
  Use `--folder`.
- Whatever the assistant reads is sent to that assistant's AI service
  under that service's terms. QuantiSheet itself sends nothing anywhere.
- Your IT department's `DisableAI` policy turns the server off.
- It only reads unless you start it with `--allow-changes` (above).
  Pricing items and filing RFIs from the assistant are not built.

# Cloud AI or another AI inside QuantiSheet with your own key

Plan item 7, part 2. Review > **AI Connection (Local, Cloud AI or Another
AI)** picks
where QuantiSheet's own AI features (summaries, spec checks, Find RFIs,
Ask the Project, proposal drafts, translations) run:

- **Local AI on this PC** (the default): the local AI runtime, nothing leaves the PC.
- **Cloud AI, with my own API key**: the same features send their prompts,
  which carry the documents' text, to the Cloud AI provider
  and the provider bills the key. Pick the most capable model (default),
  the faster one or the fastest. **Test the Key** sends one tiny request.

The key is kept encrypted by the computer's own key store, like the other
keys QuantiSheet stores: Windows' own encryption, the macOS Keychain, or
the Linux keyring (Secret Service). On a computer with none of these, the
AI Connection window says, before you save, that the key will be kept
unencrypted in QuantiSheet's settings file. Switching back to the local AI keeps the key for next
time. The IT policy `DisableCloudAI` (or `DisableAI`, `OfflineMode`)
turns the Cloud AI choice off.

## Another AI service (December 7, 2026)

- **Another AI service, with my own key**: pick **Preset A**,
  **Preset B**, **Preset C**, **Preset D** (one key
  that reaches many AIs), **An AI program on this PC** (LM Studio or any
  program that serves the common chat format on localhost), or
  **Another service - type its address** for anything else your company
  uses. Any service that accepts the common chat request (`POST
  <address>/chat/completions` with a bearer key) works; most do.
- Paste the key, click **List Models** to see the models that key can
  use, pick one, and **Test the Key**. No model names are built in, so
  new models show up without a QuantiSheet update.
- Each service keeps its own key (in the same key store), so switching
  between them doesn't lose a key.
- Online services must use https and requests are never redirected, so
  the key only goes to the address shown. Plain http is accepted only for
  a program on this PC.
- Privacy: with an online service on, the prompts (which carry document
  text) go to that service under your account with it. With a program on
  this PC, nothing leaves the computer.
- IT: `DisableCloudAI` turns off every online AI service (Cloud AI
  included) and so does `OfflineMode`, but both leave a program on the
  PC itself allowed; `DisableAI` turns all of it off.
