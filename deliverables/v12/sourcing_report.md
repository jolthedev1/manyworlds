# Sourcing report: biz-0001

Run `runs/airlines_v3` · 86.58 s · 31 beats · sources: wikimedia, loc, nasa, archive · HTTP: cache · ranking: heuristic

Skipped sources: **pexels**: pexels: PEXELS_API_KEY not set (free key: https://www.pexels.com/api/); **pixabay**: pixabay: PIXABAY_API_KEY not set (free key: https://pixabay.com/api/docs/)

## Source mix (share of runtime, after fallbacks)

| | Planned | Achieved | Target |
|---|---|---|---|
| Real B-roll | 51% | 17% | 40%–55% |
| AI stills + video | 31% | 64% | 20%–35% |
|   of which AI video | 9% | 9% |  |
| Graphics + evidence | 19% | 19% | 15%–25% |
| Full-screen text cards | – | 0% | ≤10% |

## Providers

| Provider | Beats searched | Queries | Results | Licence rejected | Previews | Tech rejected | Won | Hit rate | Errors |
|---|---|---|---|---|---|---|---|---|---|
| wikimedia | 21 | 160 | 275 | 11 | 112 | 29 | 2 | 10% | HttpError: 429 Too Many Requests for https://commons.wikimedia.org/w/api.php; download: 429 Too many requests - please contact noc@wikimedia.org to discuss a le |
| loc | 21 | 80 | 242 | 164 | 22 | 8 | 4 | 19% | download: 525 <none> for https://tile.loc.gov/storage-services/service/pnp/ppbd/11300/11366v.jpg |
| nasa | 21 | 160 | 66 | 0 | 44 | 4 | 2 | 10% |  |
| archive | 21 | 160 | 97 | 0 | 42 | 16 | 0 | 0% |  |

Beats sourced: **8 of 21** searched. Candidates per beat: 29.7 found, 10.5 reviewed (preview + checks).

## Cost by category

| Category | USD |
|---|---|
| ai_stills | 0.0000 |
| stock_media | 0.0000 |
| voice | 0.0000 |
| total | 0.0000 |

## Fallbacks

- **c02**: stock → ai_still: sourcing: no candidate could be confirmed and downloaded (off-topic x3, licence not confirmed x1, portrait x1)
- **s03**: stock → ai_still: sourcing: no candidate could be confirmed and downloaded (licence not confirmed x13, off-topic x5, download failed x5)
- **s04**: stock → ai_still: sourcing: all 18 candidates rejected (off-topic x10, licence not confirmed x6, portrait x1); best match scored intent 0.24 ("Engineers Work on Lunar Trailblazer's HVM³ Imaging")
- **e03**: stock → ai_still: sourcing: no results from any source
- **e04**: stock → ai_still: sourcing: no candidate could be confirmed and downloaded (licence not confirmed x15, off-topic x5, portrait x3)
- **e06**: stock → ai_still: sourcing: no candidate could be confirmed and downloaded (licence not confirmed x13, off-topic x9, portrait x2)
- **e07a**: stock → ai_still: sourcing: no candidate could be confirmed and downloaded (licence check failed x4, download failed x4, off-topic x3)
- **p02**: stock → ai_still: sourcing: all 33 candidates rejected (licence not confirmed x16, off-topic x10, blurry preview x3); best match scored intent 0.34 ('KSC-06pd2701')
- **p04**: stock → ai_still: sourcing: no candidate could be confirmed and downloaded (licence not confirmed x11, off-topic x7, download failed x5)
- **x01**: stock → ai_still: sourcing: no candidate could be confirmed and downloaded (licence not confirmed x7, off-topic x3, blurry preview x1)
- **c01** (router): no video provider: still + parallax
- **m02** (router): no video provider: still + parallax
- **r01** (router): no video provider: still + parallax

## Per beat

| Beat | Status | Winner | Score | Seen / reviewed | Why |
|---|---|---|---|---|---|
| c02 | failed |  |  | 6 / 5 | no candidate could be confirmed and downloaded (off-topic x3, licence not confirmed x1, portrait x1) |
| c03 | sourced | [Dhahran Airport Terminal, Dhahran, Saudi Arabia]. | 0.8136 | 44 / 14 | best of 14 reviewed (heuristic) |
| c04 | sourced | The Mikado's representative, Washington, D.C., Sep | 0.837 | 52 / 14 | best of 14 reviewed (heuristic) |
| c05_bg | failed |  |  | 2 / 2 | all 2 candidates rejected (portrait x1, off-topic x1); best match scored intent 0.03 ('Wikimedia New York City celebrates 20 years of Wik') |
| s01 | sourced | X-15A-2 with full scale ablative and external tank | 0.8715 | 46 / 14 | best of 14 reviewed (heuristic) |
| s02 | sourced | The world's most powerful jet engine, General Elec | 0.769 | 76 / 14 | best of 14 reviewed (heuristic) |
| s03 | failed |  |  | 37 / 14 | no candidate could be confirmed and downloaded (licence not confirmed x13, off-topic x5, download failed x5) |
| s04 | failed |  |  | 18 / 12 | all 18 candidates rejected (off-topic x10, licence not confirmed x6, portrait x1); best match scored intent 0.24 ("Engineers Work on Lunar T |
| m01 | sourced | [Close-up of hand holding an unidentified object] | 0.7387 | 75 / 14 | best of 14 reviewed (heuristic) |
| m03_bg | failed |  |  | 14 / 4 | all 14 candidates rejected (licence not confirmed x9, off-topic x3, portrait x1); best match scored intent 0.21 ('The late auction at St Eus |
| r03_bg | failed |  |  | 10 / 2 | all 10 candidates rejected (licence not confirmed x8, off-topic x2); best match scored intent 0.23 ('DSC 9045 A street vendor in a wide-brim |
| e01 | sourced | Busy day at the cargo end of the airport Boeing 77 | 0.7445 | 17 / 12 | best of 12 reviewed (heuristic) |
| e02 | sourced | LaCuCa card reader - payment terminal at supermark | 0.8641 | 21 / 14 | best of 14 reviewed (heuristic) |
| e03 | failed |  |  | 0 / 0 | no results from any source |
| e04 | failed |  |  | 26 / 11 | no candidate could be confirmed and downloaded (licence not confirmed x15, off-topic x5, portrait x3) |
| e06 | failed |  |  | 54 / 14 | no candidate could be confirmed and downloaded (licence not confirmed x13, off-topic x9, portrait x2) |
| e07a | failed |  |  | 16 / 12 | no candidate could be confirmed and downloaded (licence check failed x4, download failed x4, off-topic x3) |
| e07_bg | sourced | Shuttle Enterprise Flight To New York | 0.867 | 32 / 13 | best of 13 reviewed (heuristic) |
| p02 | failed |  |  | 33 / 14 | all 33 candidates rejected (licence not confirmed x16, off-topic x10, blurry preview x3); best match scored intent 0.34 ('KSC-06pd2701') |
| p04 | failed |  |  | 29 / 13 | no candidate could be confirmed and downloaded (licence not confirmed x11, off-topic x7, download failed x5) |
| x01 | failed |  |  | 15 / 8 | no candidate could be confirmed and downloaded (licence not confirmed x7, off-topic x3, blurry preview x1) |

## Ledger (third-party assets)

| Beat | Source | Licence | Status | Creator | Review |
|---|---|---|---|---|---|
| c03 | [loc: Balthazar Korab Studios, Ltd](https://www.loc.gov/item/2021637349/) | public_domain No known restrictions on publication (LO | lead | Balthazar Korab Studios, Ltd | LOC rights advisory: verify ("No known restrictions on publication" is the Library's advis |
| c04 | [loc: Harris & Ewing](https://www.loc.gov/item/2016878447/) | public_domain No known restrictions on publication (LO | lead | Harris & Ewing | LOC rights advisory: verify ("No known restrictions on publication" is the Library's advis |
| s01 | [nasa: NASA](https://images.nasa.gov/details/EC67-1794) | public_domain NASA media (generally not copyrighted) h | lead | NASA | NASA media guidelines: generally not copyrighted; check for third-party credit, NASA insig |
| s02 | [loc: Mcnally, Joe](https://www.loc.gov/item/2023707798/) | public_domain No known restrictions on publication (LO | lead | Mcnally, Joe | LOC rights advisory: verify ("No known restrictions on publication" is the Library's advis |
| m01 | [loc: Beard, Daniel Carter](https://www.loc.gov/item/2026160567/) | public_domain No known restrictions on publication (LO | lead | Beard, Daniel Carter | LOC rights advisory: verify ("No known restrictions on publication" is the Library's advis |
| e01 | [wikimedia: Bill Abbott](https://commons.wikimedia.org/wiki/File:Busy_day_at_the_cargo_end_of_the_airport_Boeing_777-200,_747-400_(4389602571)_(2).jpg) | cc_by_sa CC BY-SA 2.0 https://creativecommons.org | confirmed | Bill Abbott | Commons metadata (CC BY-SA 2.0) cross-checked: file page licence template matches (cc_by_s |
| e02 | [wikimedia: Syced](https://commons.wikimedia.org/wiki/File:LaCuCa_card_reader_-_payment_terminal_at_supermarket_register.jpg) | cc0 CC0 http://creativecommons.org/publicdom | confirmed | Syced | Commons metadata (CC0) cross-checked: file page licence template matches (cc0) |
| e07 | [nasa: (NASA/Scott Andrews)](https://images.nasa.gov/details/201204270033HQ) | public_domain NASA media (generally not copyrighted) h | lead | (NASA/Scott Andrews) | NASA media guidelines: generally not copyrighted; check for third-party credit, NASA insig |

Plus 28 owned/generated entries (coded graphics, stand-in/generated stills).

## QC

Passed: **False**

- major: source_mix: real B-roll is 17% of runtime (target 40%-55%)
- major: source_mix: AI stills + video is 64% of runtime (target 20%-35%)
- minor: licence_review: c03: loc: Balthazar Korab Studios, Ltd - LOC rights advisory: verify ("No known restrictions on publication" is the Library's advisory, not a licence); licence is a lead: verify on the source page before publishing
- minor: licence_review: c04: loc: Harris & Ewing - LOC rights advisory: verify ("No known restrictions on publication" is the Library's advisory, not a licence); licence is a lead: verify on the source page before publishing
- minor: licence_review: s01: nasa: NASA - NASA media guidelines: generally not copyrighted; check for third-party credit, NASA insignia and identifiable people; licence is a lead: verify on the source page before publishing
- minor: licence_review: s02: loc: Mcnally, Joe - LOC rights advisory: verify ("No known restrictions on publication" is the Library's advisory, not a licence); licence is a lead: verify on the source page before publishing
- minor: licence_review: m01: loc: Beard, Daniel Carter - LOC rights advisory: verify ("No known restrictions on publication" is the Library's advisory, not a licence); licence is a lead: verify on the source page before publishing
- minor: licence_review: e07 backdrop: nasa: (NASA/Scott Andrews) - NASA media guidelines: generally not copyrighted; check for third-party credit, NASA insignia and identifiable people; licence is a lead: verify on the source page before publishing
- minor: attribution: e01: credit in description: "Busy day at the cargo end of the airport Boeing 777-200, 747-400 (4389602571) (2)" by Bill Abbott, CC BY-SA 2.0 (https://creativecommons.org/licenses/by-sa/2.0), via Wikimedia Commons
