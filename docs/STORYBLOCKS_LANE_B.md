# Storyblocks footage in a standalone platform

The platform runs on its own. Claude Code is only how it was built. Storyblocks licenses its MCP connector for use
inside Claude or ChatGPT apps, and our software calling it directly is not clearly permitted. So the platform has
two legitimate routes. A third, optional route needs a person in a Claude app.

1. **Storyblocks API (the intended route).** `studio/sourcing/sources/storyblocks.py` is built and turned off. It
   needs API access from Storyblocks and a small relay we host, because their HMAC key must not sit in the
   pipeline. Once both exist, Storyblocks is searched like any other source.
2. **Your own downloads (works today, no API).** Each run writes `inbox/<video_id>/WORK_ORDER.md`: the real-footage
   shots, their length, what each must show and searches to try. Download the clips you want from
   storyblocks.com, which your licence covers. Put them in that folder and add one `handoff.jsonl` line per file
   with `"access_route": "web:subscriber-download"`. The next run checks each file and its sha256, ledgers it, and
   cuts it into its shot.
3. **Optional: a Claude app session with the connector** (`mcp:claude.ai-connector` / `mcp:claude-code-connector`).
   This route fills the same work order and needs a person in a Claude or ChatGPT app. The platform never
   depends on it.

On every route: one clip per shot, and only clips you will use (Storyblocks forbids stockpiling). `unused_ratio`
reports the share of downloads that never reached the cut. Beats left empty fall back to the free archives.
`inbox/` is git-ignored because it holds licensed media.
