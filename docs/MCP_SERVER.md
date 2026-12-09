# QuantiSheet for AI assistants (MCP server)

Plan item 7, part 1 (December 6, 2026). Claude and other assistants that
speak the Model Context Protocol (MCP) can read your drawings, markups,
takeoff quantities and price database through QuantiSheet. It is off
until you add it to an assistant, it runs only while the assistant is
open, and it never changes a file.

## What the assistant can ask for

| Tool | What it returns |
|---|---|
| `pdf_info` | Pages, sheet sizes, title, how many markups and takeoff measurements |
| `search_text` | Every hit of a word or phrase, with the page and a snippet |
| `page_text` | The text of one page (cut at 20,000 characters) |
| `list_markups` | Each markup's page, kind, subject, comment, author and status; for a measurement, its kind, quantity and unit |
| `takeoff_quantities` | Measurements grouped by subject, kind and unit with totals; ones still waiting for review are listed apart and not totalled |
| `search_prices` | Price database items matching the words: unit, material, labor, equipment, subcontract |

So you can ask, for example: "How many square feet of carpet are taken
off in C:\Jobs\Elm St\A-101.pdf, and what does the price database say
carpet tile costs?"

## Add it to Claude Desktop

Settings > Developer > Edit Config opens `claude_desktop_config.json`.
Add QuantiSheet (change the folder to where your jobs are):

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

Restart Claude Desktop. QuantiSheet's tools appear under the tools
button in a new chat.

## Add it to Claude Code

```
claude mcp add quantisheet -- "C:\Program Files\QuantiSheet\QuantiSheet.exe" mcp --folder C:\Jobs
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

Most programs that take a JSON file use the same layout as the Claude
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
- Version one only reads. Adding markups, pricing items and filing RFIs
  from the assistant are the next steps of plan item 7.

# Claude or another AI inside QuantiSheet with your own key

Plan item 7, part 2. Review > **AI Connection (Local, Claude or Another
AI)** picks
where QuantiSheet's own AI features (summaries, spec checks, Find RFIs,
Ask the Project, proposal drafts, translations) run:

- **Local AI on this PC** (the default): Ollama, nothing leaves the PC.
- **Claude, with my own API key**: the same features send their prompts,
  which carry the documents' text, to Anthropic (`api.anthropic.com`)
  and Anthropic bills the key. Pick Claude Opus 5.5 (default), Sonnet 5.5
  or Haiku 5.5. **Test the Key** sends one tiny request.

The key is kept encrypted by the computer's own key store, like the other
keys QuantiSheet stores: Windows' own encryption, the macOS Keychain, or
the Linux keyring (Secret Service). On a computer with none of these, the
AI Connection window says, before you save, that the key will be kept
unencrypted in QuantiSheet's settings file. Switching back to the local AI keeps the key for next
time. The IT policy `DisableCloudAI` (or `DisableAI`, `OfflineMode`)
turns the Claude choice off.

## Another AI service (December 7, 2026)

- **Another AI service, with my own key**: pick **Grok (xAI)**,
  **ChatGPT (OpenAI)**, **Gemini (Google)**, **OpenRouter** (one key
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
- IT: `DisableCloudAI` turns off every online AI service (Claude
  included) and so does `OfflineMode`, but both leave a program on the
  PC itself allowed; `DisableAI` turns all of it off.
