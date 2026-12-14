# Storyblocks footage in a standalone platform

The platform runs on its own. Claude Code is only how it was built. Storyblocks licenses its MCP connector for use
inside Claude or ChatGPT apps, and our software calling it directly is not clearly permitted. So the platform has
two legitimate routes. A third, optional route needs a person in a Claude app.

1. **Storyblocks API (the intended route).** `studio/sourcing/sources/storyblocks.py` is built and turned off. It
   needs API access from Storyblocks and a small relay we host, because their HMAC key must not sit in the
   pipeline. Once both exist, Storyblocks is searched like any other source.
2. **Your own downloads (works today, no API).** Each run writes `inbox/<video_id>/WORK_ORDER.md`: the real-footage
   shots, their length, what each must show and searches to try (`python -m studio.sourcing.brokered order <video_id>`
   prints it). Download the clips you want from storyblocks.com, which your licence covers, then add each one:

   ```bash
   python -m studio.sourcing.brokered add biz-0001 ~/Downloads/clip.mp4 --beat c01 \
       --asset-id SBV-338 --url https://www.storyblocks.com/video/stock/... --licensee "Your Ltd"
   ```

   That copies the file into the inbox and writes its handoff line (route `web:subscriber-download`, the licence,
   the sha256). Set `STUDIO_LICENSEE` in `.env` to skip `--licensee`. The next run checks each file, ledgers it
   and cuts it into its shot.
3. **Optional: a Claude app session with the connector** (`mcp:claude.ai-connector` / `mcp:claude-code-connector`).
   This route fills the same work order and needs a person in a Claude or ChatGPT app. The platform never
   depends on it.

On every route: one clip per shot, and only clips you will use (Storyblocks forbids stockpiling). `unused_ratio`
reports the share of downloads that never reached the cut. Beats left empty fall back to the free archives.
`inbox/` is git-ignored because it holds licensed media.
