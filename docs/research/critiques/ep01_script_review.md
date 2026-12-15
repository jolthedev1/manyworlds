# EP01 "The Airline That Became a Bank": script review

Reviewed: `examples/ep01_airline_bank/script.txt` (344 words) against `docs/research/episodes/airline_bank_factbase.md`.
Revised script: `examples/ep01_airline_bank/script_revised.txt` (398 words, about 2:25 at 165 wpm).

## (a) Factual and precision problems

| # | Original | Problem | Fix (used in revision) |
|---|---|---|---|
| 1 | "United Airlines told investors that one part of the company was worth almost twenty-two billion" | True but hides that it is United's own 12x-2019-EBITDA estimate, made while raising debt. A pedant calls it a sales number presented as a valuation. | "put a price on one piece of itself, using its own math. About twenty-two billion dollars." (Optional on-screen: "12 x 2019 EBITDA", 8-K, June 15 2020.) |
| 2 | "That same week" | Market cap ($39.66 x 290.4M = ~$11.5B) is the June 12 (Friday) close. The 8-K was filed Monday June 15, which is a different week. | "As United made that number public, the stock market valued..." On-screen date: June 12, 2020. |
| 3 | "valued the entire airline, every plane, every gate, every route, at about eleven and a half" | The biggest error. $11.5B is equity market cap only. United carried roughly $30B of debt and leases pro forma, so the planes and gates were worth far more. Comparing an EBITDA-multiple value (an enterprise-style figure) with equity value without debt is the classic dunk. | "the stock market valued all of United's shares at about eleven and a half billion." |
| 4 | "The part was worth nearly twice the whole" | Same issue. Only true against the stock. | "One piece, worth nearly twice the whole company's stock." |
| 5 | "It started in 1926, flying the mail" | United's roots are 1926 (Varney Air Lines, airmail). The United Air Lines name dates from 1931. The mail detail is SECONDARY. | "Since a mail plane took off in nineteen twenty-six". Do not say "United was founded in 1926". |
| 6 | "American Airlines started paying passengers back in miles. United followed almost immediately." | Fine. Do not call AAdvantage "the first" (Texas International, 1979). "Within days" is SECONDARY (6 to 10 days). | "launched the first big modern frequent flyer program. United followed within days." |
| 7 | "MileagePlus took in five point three billion... more than seventy percent of it came from partners, not from passengers" | $5.33B is cash from mile sales; 71% third parties is correct. "Not from passengers" is misleading: the other $1.53B came from United itself buying miles for flyers. | "United sold five point three billion dollars of miles. More than seventy percent came from partners, mostly Chase." (Do not give a Chase-only number.) |
| 8 | "about one mile in seven would never be spent at all" | 14% breakage is United's estimate, not a fact. | "United expected about one mile in seven to never be spent at all." |
| 9 | "burning through forty million dollars a day" | Correct as Q2 2020 average cash burn. Must not become "losing". | Kept, plus "of cash". |
| 10 | "Miles earned by flying fell ninety-seven percent" | Source: "down ~97% for April and May combined". Needs "about" and the window. | "In April and May, miles earned by flying fell about ninety-seven percent." |
| 11 | "The program's cash flow went up. ... They never stopped swiping." | Net cash flow rose (~$590M, up ~80%) mainly because returned miles exceeded redemptions, not only because card spend held. "Never stopped" is overstated; card spend did fall. | "People kept swiping their cards, and far fewer were cashing miles in." |
| 12 | "swept, every day, into an account the lenders controlled" | Filing says swept daily into a segregated collection account with lenders paid first. "Controlled" overstates it. | "into an account where lenders got paid first." |
| 13 | "borrowed almost twenty-six billion dollars against their points" | $25.8B is right. "Points" is loose: the collateral was the programs (brand, data, IP, partner cash accounts), not the miles balances. | "about twenty-six billion dollars, lent against frequent flyer programs." |
| 14 | "United paid it all back by 2025" | Correct (notes redeemed July 7, 2025). | "United paid its loan back by July twenty twenty-five." |

All other numbers ($6.8B, $9B, $10B, under a year, Cayman, brand and member data) check out.

## (b) Top writing problems

1. **The hook was strong only because it was wrong.** Once you say "stock", it needs a new edge. Fix: "using its own math" adds intrigue (the company graded itself), and "Not a plane. Not a route." keeps the reveal beat.
2. **Momentum dies at 0:15.** "Yosemite. Hawaii. New York." is a poster montage with no question attached. Cut it to one line that sets up the closing callback ("sold one thing. The trip.").
3. **The lender logic was missing.** The original never says why a lender would take miles over planes. The real argument is in the filings: 2008 recession, airline revenue down 19%, program down 2%. COVID repeated the pattern. Added, and framed as "That was the pitch."
4. **No stakes or concrete detail.** Added the illustrative 2 cents vs 1 cent spread (the money printer, in one image) and the default clause: if United kills the program, the loan defaults. "United could not walk away from its coupon" is the stakes line.
5. **AI-ish and TTS rhythm.** "United had found a way to print its own currency" was fine but buried. "Then... Then... Then" chains read as a list. The revision uses a question beat before the cash-flow reveal ("And the program's cash flow? It went up.") and short sentences before each number so the TTS pauses before reveals. Years and numbers are written as they should be spoken.

Re-hook map (165 wpm): 0:00 valuation paradox; 0:25 1981 coupon; 0:40 banks buy miles / 2 vs 1 cent; 1:05 planes parked, cash flow up; 1:25 the pitch / default clause; 1:55 $26B across three airlines; 2:10 callback.
