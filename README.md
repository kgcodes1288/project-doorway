# Project Doorway

Every small business deserves a front door online.

Project Doorway finds local businesses that are listed on Google but have no website, builds each one a clean static site, and hosts a preview the owner can see before they decide anything.

## How it works

1. **Scout.** A lead agent finds businesses with a Google listing and no website, and writes a lead file.
2. **Build.** The factory picks a template for the trade, writes the copy from the lead, renders the site, and checks it in a real browser at desktop and phone sizes.
3. **Host.** The finished static site goes to Cloudflare at `<business>.<preview-domain>`, with a preview banner and `noindex`.
4. **Reach out.** The lead agent sends the owner a short email with the preview link and screenshots.
5. **Go live.** If the owner wants it, the site moves to their own domain. Previews stay up 7 days after the owner is emailed (30 days at most if never emailed).

## Hand-off

The lead agent and the factory never talk directly. They share a git repo of JSON files:

| Folder | Written by | Contents |
|---|---|---|
| `leads/<lead_id>.json` | lead agent | business details, see [`schema/lead.schema.json`](schema/lead.schema.json) |
| `results/<lead_id>.json` | factory | preview URL, screenshots, status, see [`schema/result.schema.json`](schema/result.schema.json) |
| `outcomes/<lead_id>.json` | lead agent | emailed, replied, paid, declined, see [`schema/outcome.schema.json`](schema/outcome.schema.json) |

Each side writes only its own folders. Lead data lives in a separate private repo, never in this one.

To ask for changes, the lead agent adds `revision_notes` to the lead file and pushes it again. The factory rebuilds and bumps `revision` in the result.

Supported trades are listed in [`templates.json`](templates.json). Leads for other trades come back with status `unsupported`.

See [`examples/`](examples/) for a sample lead and result, and [`docs/LEAD_AGENT.md`](docs/LEAD_AGENT.md) for the full lead agent guide.

## Repo layout

```
schema/          JSON schemas for the hand-off files
examples/        a sample lead and result
docs/            guides, starting with the lead agent guide
hosting/         Cloudflare Worker that serves the previews
templates.json   supported trades
templates/       page template shared by all trades (trade settings in templates.json)
factory/         build, QA and deploy script plus its systemd timer
```

## Status

Live. The factory runs on a home server every 2 minutes: it builds new leads with Claude Code, checks each site in a headless browser, deploys it to `<lead_id>.doorwaysite.com`, and pushes the result. Templates ready for all 7 trades: home services, restaurant, salon, auto, health, fitness, retail.
