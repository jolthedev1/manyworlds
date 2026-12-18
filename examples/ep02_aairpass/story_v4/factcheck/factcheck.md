# Fact check

**Gate status: BLOCKED** (lock refused)

## Blockers
- CX02 on-screen quote "We thought originally it would be something that firms would buy for top employe" is UNVERIFIABLE-HERE; would be settled by reading: www.ibtimes.com, www.latimes.com
- CX03 on-screen quote "It soon became apparent that the public was smarter than we were." is UNVERIFIABLE-HERE; would be settled by reading: www.ibtimes.com, www.latimes.com
- CX06 on-screen quote "kind of took hold of me." is UNVERIFIABLE-HERE; would be settled by reading: archive.triblive.com, www.latimes.com, www.traveller.com.au
- CX16 on-screen quote "If American determines that an AAirpass has been fraudulently used, American res" is SNIPPET-ONLY; would be settled by reading: law.justia.com, thepointsguy.com
- CX17 on-screen quote "Holder will thereupon forfeit all rights to the AAirpass, without refund." is SNIPPET-ONLY; would be settled by reading: law.justia.com, thepointsguy.com
- CX21 on-screen quote "filed voluntary petitions for reorganization under Chapter Eleven." is CONTRADICTED; would be settled by reading: www.aa.com, www.sec.gov
- CX21 contradicted and not fixed: The companies, it reads, "filed voluntary petitions for reorganization under Chapter Eleven." The ai -> The SEC Form 8-K reads 'filed voluntary petitions for reorganization under Chapter 11' (using the numeral 11, not 'Eleven').

## Run notes
- claim extraction failed (factcheck.extract: hit max_tokens (10000 output tokens, 31 of them reasoning)); claims come from code coverage only

## Status counts
- CONTRADICTED: 4
- UNVERIFIABLE-HERE: 16
- SNIPPET-ONLY: 4
- VERIFIED-SECONDARY: 0
- VERIFIED-PRIMARY: 2

## Network
Refused by the network proxy (recorded; no mirrors, caches or archive copies were used):
- news.aa.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- www.ibtimes.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- law.justia.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- www.foxnews.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- www.latimes.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- www.pressherald.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- slate.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- archive.triblive.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- www.explore.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- thepointsguy.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- www.traveller.com.au: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- simpleflying.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- www.dallasnews.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- www.pacermonitor.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- migflug.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>
- www.aa.com: URLError: <urlopen error Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)>

Hosts that would settle the open items: news.aa.com (CX01, CX22, CX23, CX25), slate.com (CX01, CX09, CX22), www.ibtimes.com (CX02, CX03, CX13), www.latimes.com (CX02, CX03, CX04, CX05, CX06, CX07, CX09, CX10, CX11, CX12, CX13, CX14, CX18, CX19), archive.triblive.com (CX04, CX06, CX07, CX14), law.justia.com (CX04, CX05, CX14, CX15, CX16, CX17, CX19), www.foxnews.com (CX04), www.traveller.com.au (CX05, CX06), www.pressherald.com (CX07, CX12, CX13, CX18), fred.stlouisfed.org (CX08, CX09), simpleflying.com (CX10, CX11), www.explore.com (CX10), thepointsguy.com (CX12, CX14, CX15, CX16, CX17), www.npr.org (CX12, CX18), www.dallasnews.com (CX18), migflug.com (CX19), www.pacermonitor.com (CX19), www.aa.com (CX21), www.sec.gov (CX21, CX26)

## Claims
| ID | Sent. | Kind | Claim | Status | Evidence | Note | Fix |
|---|---|---|---|---|---|---|---|
| CX01 | 38 | number | The pass was not the only promise American made in 1981, and the other one is still running. | SNIPPET-ONLY | snippet:supports news.aa.com | Only a search snippet from a 2021 American Airlines press release is available; it confirms AAdvantage launched in 1981 and was still running 40 years later in 2021. |  |
| CX02 | 41 | quote (on screen) | "We thought originally it would be something that firms would buy for top employees." Companies, in other words, buying a perk for their top employees. | UNVERIFIABLE-HERE | snippet:unclear www.latimes.com | The Los Angeles Times snippet does not contain the quote or mention firms buying the pass for top employees. |  |
| CX03 | 43 | quote (on screen) | "It soon became apparent that the public was smarter than we were." Smarter is a generous word from a man on the wrong end of the trade. | UNVERIFIABLE-HERE | snippet:unclear www.latimes.com | The Los Angeles Times snippet does not contain the quote. |  |
| CX04 | 45 | number | So Steven Rothstein, working in investment banking in 1987, bought one. | UNVERIFIABLE-HERE | snippet:unclear www.latimes.com | The Los Angeles Times snippet confirms Steven Rothstein bought an unlimited AAirpass, but does not mention 1987 or investment banking. |  |
| CX05 | 46 | number | Two years later he added the companion feature, for $150,000 more. | UNVERIFIABLE-HERE | snippet:unclear www.latimes.com | The Los Angeles Times snippet mentions paying more than $350,000 total for the pass and companion ticket, but does not mention two years later or $150,000. |  |
| CX06 | 48 | quote (on screen) | The pass, he said, "kind of took hold of me." | UNVERIFIABLE-HERE | snippet:unclear www.latimes.com | The Los Angeles Times snippet does not contain the quote. |  |
| CX07 | 49 | number | So he flew: more than 30 million miles by 2012. | UNVERIFIABLE-HERE | snippet:unclear www.latimes.com | The Los Angeles Times snippet does not mention 30 million miles or 2012. |  |
| CX08 | 56 | number | The prime rate, in 1993, averaged 6 percent. | CONTRADICTED | direct-read:unclear fred.stlouisfed.org; direct-read:unclear fred.stlouisfed.org; official-data:contradicts fred.stlouisfed.org; snippet:unclear www.latimes.com | FRED official data (series RIFSPBLPNA) confirms the 1993 annual average bank prime loan rate was 6 percent (6.00). [code: official data contradicts it] | applied |
| CX09 | 57 | number | Borrowed at that rate, the same money costs about $15,000 a year. | CONTRADICTED | official-data:contradicts fred.stlouisfed.org; snippet:unclear www.latimes.com | While FRED confirms the 6 percent rate in 1993, no source here states the principal amount ($250,000) or the $15,000 annual interest figure. [code: official data contradicts it] | applied |
| CX10 | 60 | number | The pass with a companion went to $600,000, and by the early nineties to just over $1 million. | UNVERIFIABLE-HERE | snippet:unclear www.latimes.com | The snippet attached to this claim does not include the $600,000 or $1 million price increases. |  |
| CX11 | 61 | number | It stopped selling unlimited passes altogether in 1994. | CONTRADICTED | snippet:contradicts www.latimes.com | Saying American stopped selling unlimited passes altogether in 1994 is contradicted by the 2004 Neiman-Marcus catalog offering. Correct: American stopped selling unlimited passes in 1994, but offered the unlimited AAirpass once more in 2004 in the Neiman-Marcus Christmas catalog for $3 million ($2 m | applied |
| CX12 | 71 | number | By American's own estimate, Rothstein and one other man were each costing the airline more than $1 million a year, in seats, taxes and miles. | UNVERIFIABLE-HERE | snippet:unclear www.npr.org | The NPR snippet says Rothstein was costing about a million dollars a year in lost business opportunity and Vroom flew $5.4 million worth of flights over five years, but does not mention seats, taxes and miles or more than $1 million for Rothstein. |  |
| CX13 | 72 | number | American's estimate was nearly three times what each man had paid: more than $350,000, once. | UNVERIFIABLE-HERE | snippet:unclear www.latimes.com | The Los Angeles Times snippet confirms each paid more than $350,000, but does not state American's annual cost estimate. |  |
| CX14 | 74 | number | Cade's team pulled Rothstein's bookings: 3,009 reservations in less than four years. | UNVERIFIABLE-HERE | snippet:unclear law.justia.com | The Justia snippet confirms American reviewed Rothstein's booking records, but does not mention Cade, 3,009 reservations, or less than four years. |  |
| CX15 | 104 | number | Number 12, headed Fraudulent Usage. | SNIPPET-ONLY | snippet:supports law.justia.com | Supported by a search snippet of the court opinion quoting Paragraph 12: FRAUDULENT USAGE. |  |
| CX16 | 105 | quote (on screen) | "If American determines that an AAirpass has been fraudulently used, American reserves the right to revoke the AAirpass and all privileges associated with it."  | SNIPPET-ONLY | snippet:supports law.justia.com | The quoted sentence appears verbatim in the Justia search snippet of the court opinion. |  |
| CX17 | 108 | quote (on screen) | "Holder will thereupon forfeit all rights to the AAirpass, without refund." If American determined the pass had been used fraudulently, it could revoke it witho | SNIPPET-ONLY | snippet:supports law.justia.com | The quoted clause appears verbatim in the Justia search snippet of the court opinion. |  |
| CX18 | 110 | number | Jacques Vroom is checking in at London Heathrow on the thirtieth of July, 2008. | UNVERIFIABLE-HERE | snippet:unclear www.npr.org | The NPR snippet does not mention London Heathrow or July 30, 2008. |  |
| CX19 | 123 | number | Rothstein filed his suit in 2009, and the reported claim was $7 million. | UNVERIFIABLE-HERE | snippet:unclear law.justia.com | The Justia snippet shows the case was filed in 2009 (1:2009cv02770), but does not mention a $7 million claim. |  |
| CX20 | 135 | number | American and its parent, AMR, sent a filing of their own to a different court on the 29th of November, 2011, five months after the win. | VERIFIED-PRIMARY | direct-read:supports www.sec.gov | SEC Form 8-K confirms AMR Corporation and American Airlines, Inc. filed Chapter 11 petitions on November 29, 2011 in the U.S. Bankruptcy Court for the Southern District of New York. |  |
| CX21 | 136 | quote (on screen) | The companies, it reads, "filed voluntary petitions for reorganization under Chapter Eleven." The airline that had beaten Steven Rothstein was now the debtor. | CONTRADICTED | direct-read:unclear www.sec.gov; snippet:unclear law.justia.com | The quoted words were not found verbatim in the SEC filing because the filing uses 'Chapter 11' rather than 'Chapter Eleven'; substance is accurate. Correct: The SEC Form 8-K reads 'filed voluntary petitions for reorganization under Chapter 11' (using the numeral 11, not 'Eleven'). | rejected: spoken/display would drift |
| CX22 | 144 | number | American made another promise in 1981, to far more people than a few men in first class, and we have only read one of them. | UNVERIFIABLE-HERE | search-answer:unclear  | The search answer confirms AAdvantage began May 1, 1981 by invitation-only, but does not settle the comparison to far more people. |  |
| CX23 | 148 | number | On the 1st of May, 1981, American launched AAdvantage, one of the first modern frequent-flyer programs. | UNVERIFIABLE-HERE | search-answer:supports  | Supported by a search answer from American Airlines' newsroom. [code: no supporting evidence in the bundle] |  |
| CX24 | 150 | quote (on screen) | "we reserve the right to change the terms of the AAdvantage program at any time and without notice." In plain words: the cost of an award can move after the mil | VERIFIED-PRIMARY | direct-read:match www.sec.gov | The quoted words were found verbatim in American Airlines' SEC Form 10-K. |  |
| CX25 | 156 | number | So give that sentence its size: by 2021, its 40th year, the program had 115 million members. | UNVERIFIABLE-HERE | search-answer:supports  | Supported by a search answer from American Airlines' 2021 40th-anniversary press release. [code: no supporting evidence in the bundle] |  |
| CX26 | 157 | number | That March, American borrowed $10 billion against it, through a newly formed company in the Cayman Islands. | UNVERIFIABLE-HERE | direct-read:unclear www.sec.gov; direct-read:unclear www.sec.gov; search-answer:supports  | The SEC excerpts confirm the March 24, 2021 financing through AAdvantage Loyalty IP Ltd. (Cayman Islands) and list $3.5 billion in 2026 notes and $3.0 billion in 2029 notes ($6.5 billion), but do not show the remaining $3.5 billion to total $10 billion. |  |

## House lint after fixes
- 2 questions in a row
