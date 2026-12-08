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

# Claude inside QuantiSheet with your own API key

Plan item 7, part 2. Review > **AI Connection (Local or Claude)** picks
where QuantiSheet's own AI features (summaries, spec checks, Find RFIs,
Ask the Project, proposal drafts, translations) run:

- **Local AI on this PC** (the default): Ollama, nothing leaves the PC.
- **Claude, with my own API key**: the same features send their prompts,
  which carry the documents' text, to Anthropic (`api.anthropic.com`)
  and Anthropic bills the key. Pick Claude Opus 5.5 (default), Sonnet 5.5
  or Haiku 5.5. **Test the Key** sends one tiny request.

The key is kept with Windows' own encryption, like the other keys
QuantiSheet stores. Switching back to the local AI keeps the key for next
time. The IT policy `DisableCloudAI` (or `DisableAI`, `OfflineMode`)
turns the Claude choice off.
