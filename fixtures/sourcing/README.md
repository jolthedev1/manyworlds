# Sourcing fixtures

`cassettes/` holds recorded HTTP responses for `studio.sourcing.http.CassetteHttp`.
File name: `<host>-<request_key(url, params)>.json` (JSON responses) or `.bin` (bytes: previews).
Secret params (`key`, `api_key`, ...) are not part of the key and headers are never stored, so
no API key is in any file. Replay with `STUDIO_SOURCING_HTTP=replay` (tests do this directly).

## Real recordings (live, 2026-12-11, through the sandbox proxy)

| provider  | what was recorded |
|-----------|-------------------|
| nasa      | `images-api.nasa.gov/search` photo + video for the 10 queries below; `~small`/`~thumb` previews and `collection.json` (resolve_download) for the top 4 photos / top 2 videos |
| archive   | `archive.org/advancedsearch.php` photo (`mediatype:image`) + video (`mediatype:movies`), licence-filtered; `services/img` previews and `archive.org/metadata/<id>` (resolve_download) for the top 4 / top 2 |
| loc       | `www.loc.gov/photos/?fo=json` for the 10 queries; 640px `tile.loc.gov` previews and the item JSON (`<item>?fo=json&at=item,resources`, confirm_license) for the top 4 |
| wikimedia | `commons.wikimedia.org/w/api.php` generator=search photo (`filetype:bitmap`) + video (`filetype:video`); thumbnails from `upload.wikimedia.org` and the file-page wikitext (confirm_license) for the top 4 photos / top 2 videos — see the coverage note below |

Queries: "parked airliners desert", "airport terminal night", "jet engine", "airliner cockpit",
"credit card payment terminal", "airplane cabin passengers", "runway lights night",
"aircraft hangar", "trading floor stock exchange", "departure board airport" (limit 8).
Coverage notes:
- nasa: every query searched; many return 0 hits (the API ANDs all words), e.g. "credit card
  payment terminal", "trading floor stock exchange", "departure board airport".
- archive: every query searched (photo + video); several 0-hit photo queries.
- loc: every query searched (photos only). Two searches first failed with a truncated body
  (IncompleteRead) and one with Cloudflare 525; re-recorded successfully.
- wikimedia: heavily rate limited from the sandbox (429 on most API calls, long Retry-After).
  Recorded: "jet engine", "airport terminal night", "airliner cockpit" (photo + video) and
  "runway lights night" (photo; video = 0 hits), with 22 file-page wikitexts. The other six
  queries were not recorded. Most thumbnails were refused by upload.wikimedia.org with
  "429 ... does not comply with our robot policy" (the User-Agent has no contact info), so only
  15 previews are stored.

Full media files were not recorded (only previews and the metadata needed to resolve them).

## Synthetic (hand-authored) cassettes

No Pexels/Pixabay keys were available, so these follow each API's documented response shape,
with ids 9000001+ and URLs containing `synthetic-fixture`. They are not real media.

- `api.pexels.com-49013c2a463893ecd65af730.json` — Pexels `/v1/search`, "airport terminal night"
- `api.pexels.com-0ef8fcde48c0e6df7ef66169.json` — Pexels `/videos/search`, "airport terminal night"
- `pixabay.com-d2f7b5bce462db332d6c28b0.json` — Pixabay `/api/`, "airport terminal night"
- `pixabay.com-e8eb45aa8ae6084d4e5c6f00.json` — Pixabay `/api/videos/`, "airport terminal night"
- `commons.wikimedia.org-840b8548fbf1cc7e64f4408f.json` — file page "File:Synthetic fixture copyvio.jpg" (has `{{copyvio}}`)
- `commons.wikimedia.org-735af77c09884fb3f1453fbf.json` — file page "File:Synthetic fixture license mismatch.jpg" (only `{{cc-by-nc-sa-2.0}}`)
- `www.loc.gov-c80c8af626d1d43a8f954295.json` — LOC item "synthetic-fixture-restricted" ("Publication may be restricted")

Each synthetic JSON also carries a `_synthetic_fixture` key (Wikimedia/LOC ones) or
`synthetic-fixture` in every id/URL (Pexels/Pixabay).
