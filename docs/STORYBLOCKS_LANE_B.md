# Storyblocks through Claude (lane B)

Storyblocks' MCP terms allow it to be used by "an authorized third-party AI agent or assistant (for example,
Claude)". They do not allow our own Python runtime to call `mcp.storyblocks.com` or reuse its sign-in. So the
pipeline never talks to Storyblocks. A Claude session that has the connector does the searching and downloading,
and the pipeline picks up what that session leaves in a folder.

## Once: connect the connector

1. In claude.ai, open Settings → Connectors → Add custom connector. Use the URL `https://mcp.storyblocks.com/mcp`,
   then sign in with the Storyblocks account on the paid plan.
2. Start a Claude Code session on this repository with that connector turned on. If downloads are refused by the
   network, allow the Storyblocks download host in the environment's network settings.

## Each video

1. Run the pipeline once, as a plan-only pass or as a normal run. At the asset stage it writes
   `inbox/<video_id>/request.json` and `inbox/<video_id>/WORK_ORDER.md`. These list the real-footage beats, how
   many seconds each needs, what the shot must show, and the searches to try.
2. In the connector session, say: "Do the work order in inbox/<video_id>/WORK_ORDER.md." The session:
   - downloads at most one clip per beat, and only clips it would use (Storyblocks forbids stockpiling);
   - saves the files in that folder;
   - appends one line per file to `handoff.jsonl` with the licence, as the connector reports it, and the file's
     sha256.
3. Run the pipeline again. `studio/sourcing/brokered.py` then does the following:
   - checks each line: an approved route, a confirmed licence, the file inside the inbox, and a matching sha256;
   - ledgers the lines that pass, and rejects the others with a reason;
   - places each file in its beat, ahead of the free sources.

   The trimmed clip gets its own ledger entry. That entry carries the Storyblocks licence and points back to the
   original file (`cut from ledger <id>`). `unused_ratio` reports the share of downloads that never reached the cut.
   Keep it near zero.

Beats left empty fall back to the free sources (Wikimedia, NASA, LOC, Smithsonian, Internet Archive, Openverse)
as before. `inbox/` is git-ignored because it holds licensed media.
