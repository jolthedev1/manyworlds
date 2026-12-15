# Fact base: "The Airline That Became a Bank"

Research desk file for the ~3-minute explainer on US airline loyalty programs as collateral (2020–2021).
Compiled 2026-12-15. Primary sources are SEC EDGAR filings. Every URL below points to the filed document on www.sec.gov.

Confidence labels:
- **VERIFIED**: the number or wording was read in the primary filing text.
- **DERIVED**: our own arithmetic on VERIFIED inputs. The method is shown.
- **SECONDARY**: from a reputable secondary source, not checked against a primary document.
- **UNVERIFIED**: popular claim we could not find in a primary source.

---

## TL;DR: what this changes in the current script

Current script: *"In the spring of 2020, United Airlines had a problem. Its planes were parked, and it was burning through forty million dollars a day... Appraisers valued its loyalty program at almost twenty-two billion dollars. The stock market valued the entire airline at about ten."*

1. **"$40 million a day"**: correct (VERIFIED). United's Q2 2020 (April–June) cash burn "averaged $40 million a day". Guidance in late April was $40–45M/day. "Spring of 2020" fits.
2. **"Appraisers valued its loyalty program at almost $22 billion"**: **wrong attribution.** The $21.9B is United's own figure in its 8-K: 12 times MileagePlus's 2019 EBITDA. No filing we found says an appraiser produced it. Say "United itself put a value on MileagePlus of about $22 billion" or "United told investors its loyalty program was worth about $22 billion".
3. **"The stock market valued the entire airline at about ten"**: **close, but imprecise.** On June 12, 2020, the last trading day before the $21.9B figure was filed, UAL closed at $39.66. With about 290.4M shares, that is a market value of **about $11.5 billion**. In April 2020 it was about **$7–8 billion**. "About ten" falls between the two and isn't defensible for a specific date. Better: "less than twelve billion", or "about half that". The ratio on the same day was about 1.9x.
4. "Its planes were parked" is fine. The 10-Q says United "temporarily grounded certain of its mainline fleet". Q2 2020 capacity was down 87.8% year over year.

---

## 1. United MileagePlus financing (June–July 2020)

### 1.1 The $21.9B valuation is United's own EBITDA multiple, not an appraisal. VERIFIED
- **Claim:** United valued MileagePlus at about $21.9B by applying a 12x multiple to the program's 2019 EBITDA.
- **Quote:** "Multiplying MPH 2019 EBITDA by a factor of 12 equates to a MileagePlus valuation of approximately $21.9 billion."
- **Source:** United Airlines Holdings / United Airlines 8-K, Item 8.01, filed 2020-06-15 (event date June 12, 2020). https://www.sec.gov/Archives/edgar/data/100517/000110465920073190/tm2022354d3_8k.htm
- **Check:** MPH 2019 EBITDA is $1,828M (investor presentation, below). 12 × 1,828 = $21,936M, which matches.
- **Appraisers?** The 8-K, the investor presentation (Ex. 99.1), the term sheet (Ex. 99.2), the Q2 2020 10-Q and the FY2020 10-K contain no MileagePlus appraisal. "Appraised value" appears only for aircraft and spare-parts collateral. The private offering memorandum for the notes is not on EDGAR and may have contained third-party valuations, but we can't verify that. **Do not say "appraisers".**

### 1.2 Total financing: $6.8B. VERIFIED
- **Claim:** The financing was $3.8B of 6.50% senior secured notes due 2027 plus a $3.0B term loan, for $6.8B in total. It was upsized from a $5.0B committed term loan.
- **Quote (pricing 8-K, 2020-06-25):** "The Notes and the Term Loan Facility, in a total aggregate amount of $6.8 billion, replace the previously announced committed term loan facility."
- **Source:** 8-K filed 2020-06-26. https://www.sec.gov/Archives/edgar/data/100517/000110465920077050/tm2023500d1_8k.htm
- **Closing:** July 2, 2020. Notes: 6.50% fixed, mature June 20, 2027, interest paid quarterly. Term loan: LIBOR (1.0% floor) + 5.25%, matures June 20, 2027. Goldman Sachs Bank USA was administrative agent. The original commitment came from Goldman Sachs, Barclays and Morgan Stanley.
  - Quote: "On the Closing Date, the Issuers borrowed $3.0 billion in aggregate principal amount under the Term Loan Facility".
  - 8-K filed 2020-07-02: https://www.sec.gov/Archives/edgar/data/100517/000110465920080673/tm2024018-1_8k.htm
- **Original commitment (June 12):** "a term loan facility of up to $5.0 billion" (June 15 8-K, URL in 1.1).

### 1.3 Structure: what was pledged. VERIFIED
- **Borrowers:** Mileage Plus Holdings, LLC (MPH) and Mileage Plus Intellectual Property Assets, Ltd. (MIPA), described as a "newly-formed bankruptcy-remote-structured Cayman SPV to hold all IP collateral". The borrowers lent the proceeds on to United.
- **Collateral quote (June 15 8-K):** "United and MPH will contribute to MIPA their respective rights to certain MileagePlus intellectual property, including brands and member data. The debt ... will be secured on a first priority basis by ... specified cash accounts that include the accounts into which MileagePlus revenues are or will be paid by its marketing partners and by United".
- **IP list (presentation):** customer data ("member name and contact information, MileagePlus numbers ... accrual and redemption history"), domain names (e.g. mileageplus.com), trademarks ("MileagePlus", "Premier"), patents and software.
- **Cash waterfall (presentation):** all MPH revenue is "swept daily into a segregated collection account". Lenders are paid before any money goes back to MPH.
- **Lender protections:** an event of default includes "Exit, termination or cancellation of the MileagePlus program". United must keep at least $2bn of liquidity.
- **Source:** MileagePlus Investor Presentation, June 15, 2020 (Ex. 99.1). https://www.sec.gov/Archives/edgar/data/100517/000110465920073190/tm2022354d3_ex99-1.htm

### 1.4 "First" claim. VERIFIED as United's own claim
- **Quote (presentation):** "First facility to unlock value of an airline loyalty program".
- Use it as attributed: "United pitched it as the first deal of its kind". We have not independently verified it against non-US precedents.

### 1.5 Later outcome. VERIFIED
- The term loan ($1.80B outstanding) was prepaid in July 2024. The remaining $1.52B of notes was redeemed July 7, 2025.
- **Quote:** "all indebtedness secured by the MileagePlus assets have been fully repaid."
- **Source:** UAL 10-K for FY2025, filed 2026-02-12. https://www.sec.gov/Archives/edgar/data/100517/000010051726000023/ual-20251231.htm

---

## 2. United market capitalization, spring/summer 2020. DERIVED from VERIFIED inputs

| Date | Price (source) | Shares | Market cap |
|---|---|---|---|
| Apr 20, 2020 | $27.79 last sale (424B2 prospectus, Apr 2020) | ~251M before the April offering (290.4M − 39.25M offered) | **~$7.0B** |
| Apr 2020 offering | $26.50 public offering price (same 424B2) | 290.4M (Apr 30 cover) | **~$7.7B** |
| **Jun 12, 2020** | **$39.66** last sale (424B5 ATM prospectus, Jun 15 2020) | 290,432,163 (Apr 30) to 290,983,657 (Jul 17) | **~$11.5B** |
| Aug 27, 2020 | $36.22 (424B5, Aug 2020) | ~291M+ | ~$10.5B |

- Quote (ATM prospectus): "The last reported sale price of our common stock on the Nasdaq on June 12, 2020 was $39.66 per share." https://www.sec.gov/Archives/edgar/data/100517/000104746920003588/a2241873z424b5.htm
- Quote (April prospectus): "The last reported sale price of our common stock on The Nasdaq Global Select Market on April 20, 2020 was $27.79 per share." https://www.sec.gov/Archives/edgar/data/100517/000010051720000031/ual424b2042320.htm
- Share count quotes: Q1 10-Q cover, "290,432,163 shares of common stock" as of April 30, 2020. https://www.sec.gov/Archives/edgar/data/100517/000010051720000037/ual10q03312020.htm . Q2 10-Q cover, "290,983,657 shares" as of July 17, 2020. https://www.sec.gov/Archives/edgar/data/100517/000010051720000046/ual10q06302020.htm
- Mid-May 2020 trough: secondary sources say intraday prices fell to about $20 or below, which gives a market cap of roughly $6B. **SECONDARY**: no primary price source was reachable for May.
- Caveat for the script: market cap is equity value only. United also carried more than $20B of debt (pro forma total debt including leases was about $30B, from the June presentation capitalization table). "Worth more than the airline" therefore means more than the **stock market value**, not more than the enterprise value.

---

## 3. Delta SkyMiles (Sept 2020) and American AAdvantage (March 2021)

### 3.1 Delta: $9.0B. VERIFIED
- $2.5B of 4.500% senior secured notes due 2025, $3.5B of 4.750% notes due 2028, and a $3.0B term loan (LIBOR, 1.0% floor, + 3.75%) maturing in 2027. The deal was upsized from $6.5B. Issuer: SkyMiles IP Ltd., a Cayman entity.
- Quote: "the Notes and New Credit Facility will provide gross proceeds of $9.0 billion, an increase of $2.5 billion from the anticipated original $6.5 billion deal size, at a blended average annual rate of 4.75%."
- Sources: press release Ex. 99.1, 8-K 2020-09-17, https://www.sec.gov/Archives/edgar/data/27904/000168316820003165/delta_ex9901.htm . Closing 8-K 2020-09-25, https://www.sec.gov/Archives/edgar/data/27904/000168316820003281/delta_i8k.htm
- **Valuation/appraisal of SkyMiles (~$26B?): UNVERIFIED.** No valuation appears in Delta's 8-K or investor-presentation excerpts, and no appraisal appears in the Q3 2020 10-Q. Do not use $26B on air.

### 3.2 Delta and Amex: the "bank" angle. VERIFIED
- "cash received from sales to American Express declined by less than 5% year over year to $1.9 billion" (first half of 2020), while "total miles redeemed in the first six months of 2020 declined by 78%." 8-K 2020-09-14: https://www.sec.gov/Archives/edgar/data/27904/000119312520244688/d27099d8k.htm
- "Amex remuneration to Delta in 2019 totals $4.1 billion". SkyMiles "would have generated ~$6.1 billion in cash sales in 2019, on a pro forma basis". Program launched in 1981. Investor presentation excerpts (Ex. 99.1): https://www.sec.gov/Archives/edgar/data/27904/000119312520244688/d27099dex991.htm

### 3.3 American: $10.0B. VERIFIED
- $3.5B of 5.50% notes due 2026, $3.0B of 5.75% notes due 2029, and a $3.5B term loan (LIBOR, 0.75% floor, + 4.75%) due April 20, 2028. Issuer: AAdvantage Loyalty IP Ltd., a Cayman entity. Closed March 24, 2021. Upsized from $7.5B.
- Quote: "the Notes and New AAdvantage Term Loan Facility will provide gross proceeds of $10.0 billion, an increase of $2.5 billion from the anticipated original $7.5 billion transaction size, at a blended average annual coupon rate of 5.575%."
- Sources: press release 2021-03-10, https://www.sec.gov/Archives/edgar/data/6201/000000620121000024/aex991securednotespricingp.htm . Closing 8-K 2021-03-24, https://www.sec.gov/Archives/edgar/data/6201/000000620121000029/aal-20210324.htm
- Investor presentation (8-K 2021-03-08): "AAdvantage launched in 1981 ... generated ~$5.9 billion in pro forma cash sales in 2019". Also: "Reduced daily cash burn rate from nearly $100 million in April 2020 to $30 million in Q4 2020". https://www.sec.gov/Archives/edgar/data/6201/000000620121000022/aainvestorpresentation.htm
- **AAdvantage appraisal (often quoted as "$18–30B" or "$24–31.5B"): UNVERIFIED.** It is not in the public 8-K exhibits.

### 3.4 Combined
- United $6.8B + Delta $9.0B + American $10.0B = **$25.8B** borrowed against loyalty programs (DERIVED). "About $26 billion across the three airlines" is safe to say.

---

## 4. How much cash United gets from selling miles. VERIFIED

- **2019 cash from selling miles: $5.33B**, of which **$3.80B (71%) came from third parties**, mainly the Chase co-brand card, and $1.53B from United itself.
  - Quote: "~$5.3B cash flows from sales in 2019 (~12% of total United revenue) and $1.8B EBITDA (~26% of total United adjusted EBITDAR)".
  - Table: "Cash flow from sales to third parties ... 3,803" and "Total cash flow from sales ... 5,330" ($M, 2019).
  - Source: MileagePlus Investor Presentation (URL in 1.3).
- The presentation does **not** break out Chase alone. "Third parties" includes Chase/Visa, hotels, car rentals and retail. Say "mostly from Chase", not "Chase paid $3.8B".
- **Illustrative pricing** (presentation, labelled "illustrative"): a partner buys miles at $0.02 each, and MPH buys award seats from United at $0.01 per mile. This is the "printing currency" mechanic. Label it as illustrative if used.
- Chase deal extended: "Chase / Visa co-brand agreements recently extended into 2029". The FY2019 10-K says the February 2020 Chase agreement "extends the term into 2029".
- **10-K Other operating revenue (mileage-related, Chase and other partners):** $2.0B in 2019, $1.7B in 2020, $3.2B in 2025.
  - Quote (FY2019 10-K): "the Company recognized, in Other operating revenue, $ 2.0 billion ... related to the marketing, advertising, non-travel miles redeemed (net of related costs) and other travel-related benefits of the mileage revenue associated with our various partner agreements including, but not limited to, our Chase co-brand agreement."
  - https://www.sec.gov/Archives/edgar/data/100517/000010051720000010/ual201910k.htm
- **During COVID:** "Miles earned on United are down ~97% for April and May combined ... However, members are still engaging with United's third parties". MPH net cash flow for April–May 2020 was about $590M, *up* about 80% year over year, because returned miles exceeded redemptions (presentation).

## 5. Cash burn. VERIFIED
- **Actual Q2 2020:** "Cash burn during the second quarter averaged $40 million a day, including $3 million of principal payments and severance expenses." Q2 2020 earnings release (Ex. 99.1 to 8-K filed 2020-07-21). https://www.sec.gov/Archives/edgar/data/100517/000010051720000043/ual06302020erex991.htm
- **Guidance, April 30, 2020:** "The company currently expects daily cash burn to average between $40 million and $45 million during the second quarter of 2020." https://www.sec.gov/Archives/edgar/data/100517/000010051720000034/ual03312020erex991.htm
- **Definition caveat:** cash burn is "Net cash from operations, less investing and financing activities", excluding new debt, CARES Act grants and stock issuance. It is not the same thing as operating losses.
- **Revenue loss, March 2020:** "a loss of revenue of approximately $100 million per day, on average, in the last two weeks of March 2020" (8-K filed 2020-04-20, which corrected the April 3 8-K). https://www.sec.gov/Archives/edgar/data/100517/000010051720000022/ual0420208k.htm
- **Context:** Q2 2020 revenue was down 87.1% on 87.8% less capacity. It was "the most difficult financial quarter in its 94-year history" (Q2 release). 94 years means a 1926 origin.

## 6. Founding dates
- United traces itself to 1926. The Q2 2020 release says "94-year history" (VERIFIED, implies 1926). Varney Air Lines first flew April 6, 1926 (Wikidata inception for United Airlines = 1926-04-06, SECONDARY). United Air Lines was formed in 1931 as a management company for Boeing's airline subsidiaries (SECONDARY, standard histories).
- MileagePlus was "established in 1981" (VERIFIED, United presentation). AAdvantage "launched in 1981" (VERIFIED, AA presentation). SkyMiles' predecessor dates from 1981 (VERIFIED, Delta presentation: "Established: 1981"; the SkyMiles name came later).
- AAdvantage launched **May 1, 1981**. United's Mileage Plus followed within days, about 6–10 days later by different accounts (SECONDARY). AAdvantage is often called "the first", but Texas International ran an earlier mileage program in 1979 (SECONDARY). Safe phrasing: "the first big modern frequent-flyer program".

## 7. Miles as money: the liability. VERIFIED
- United's frequent flyer deferred revenue was **$5.276B at Dec 31, 2019**, $5.975B at Dec 31, 2020, and **$7.777B at Dec 31, 2025** ($3,721M current + $4,056M noncurrent).
- Breakage: "Percentage of miles earned not expected to be redeemed 14 %" (FY2019 10-K critical accounting estimates).
- Rollforward for 2019: miles awarded $2,621M, travel miles redeemed $2,213M.
- The MPH entity's own balance sheet shows "Frequent flyer deferred revenue" of $6.44B at Mar 31, 2020 (corrected presentation). This basis differs from the consolidated UAL figure, so don't mix the two.
- Sources: FY2019 10-K (URL above). FY2020 10-K: https://www.sec.gov/Archives/edgar/data/100517/000010051721000016/ual-20201231.htm . FY2025 10-K (URL in 1.5). Corrected presentation excerpts (8-K 2020-06-23): https://www.sec.gov/Archives/edgar/data/100517/000110465920075889/tm2023111d1_ex99-2.htm

## 8. Other striking verified details (United presentation, June 2020)
- 100+ million members, and 110+ partners.
- MileagePlus members produce "50%+ of United flight revenues".
- In the 2008–09 recession, "United revenue declined 19% while MPH revenue only declined 2%".
- MPH EBITDA margin in 2019 was 34%. MPH EBITDA was about 33% of UAL adjusted EBITDAR for the twelve months to Q1 2020.
- United must buy miles from MPH at a price guaranteeing MPH a "minimum margin of 20%", under a "20-year operating agreement". The airline contractually guaranteed the lender-pledged unit a profit on the airline itself.
- Member income demographics are shown in a chart. The extracted text is ambiguous, so check the slide image before quoting any percentage.

---

## Numbers safe to say on air

| Say | Backing |
|---|---|
| "United burned through about forty million dollars a day" (April–June 2020) | Q2 2020 release, VERIFIED |
| "United itself put the value of MileagePlus at about twenty-two billion dollars" | June 15, 2020 8-K, VERIFIED |
| "...twelve times what the program earned in a year" | Same 8-K, VERIFIED |
| "On that same day, the stock market valued all of United at under twelve billion" / "about half that" | DERIVED: $39.66 × 290.4M |
| "In April, the whole airline was worth seven or eight billion dollars on the stock market" | DERIVED from prospectus prices |
| "United borrowed six point eight billion dollars against its miles" | 8-Ks, VERIFIED |
| "...at six and a half percent" (the notes; the loan floated higher) | VERIFIED |
| "Delta borrowed nine billion; American, ten" | VERIFIED |
| "Together, about twenty-six billion dollars" | DERIVED |
| "In 2019, partners, mostly Chase, paid United about three point eight billion dollars for miles" | Presentation, VERIFIED (Chase share not broken out) |
| "Selling miles brought in more than five billion dollars a year" | VERIFIED ($5.33B) |
| "The lenders took the brand, the member data, and the bank accounts Chase pays into" | VERIFIED |
| "Even in April and May 2020, with flying down ninety-plus percent, the program's cash flow went *up*" | VERIFIED (~$590M vs ~$330M) |
| "Miles you haven't spent sit on United's books as a debt: over seven and a half billion dollars today" | FY2025 10-K, VERIFIED ($7.78B) |
| "United paid it all back by July 2025" | FY2025 10-K, VERIFIED |
| "Loyalty programs date to 1981" | VERIFIED |

## Do NOT say

- **"Appraisers valued MileagePlus at $22B."** The $21.9B is United's own 12x-EBITDA calculation. No appraisal appears in the public filings.
- **"The stock market valued United at $10B"** as a fact about a specific moment. It was about $7–8B in April, about $6B at the May low (secondary), and about $11.5B on June 12. Give a range or say "about half".
- **"Delta's SkyMiles was appraised at $26B" / "AAdvantage appraised at $24–31.5B".** We could not find these in any primary filing.
- **"Chase paid United $X billion"** with a specific number. The filings combine Chase with all other third parties.
- **"The loyalty program was worth more than the airline"** without "on the stock market". With roughly $20B+ of debt, the airline's enterprise value was far higher.
- **"United borrowed $5 billion."** That was the initial commitment. The final amount was $6.8B.
- **"United was the first to borrow against a loyalty program"** as a flat fact. Say "United called it the first deal of its kind".
- **"AAdvantage was the first frequent-flyer program ever."** Texas International had one in 1979. Say "first of the big modern programs".
- **"Burning $40M a day"** as losses. It is United's "cash burn" metric, which excludes financing and grant inflows. "Burning through cash" is fine.
- **"United founded 1926" without nuance.** Its roots go to 1926 (Varney Air Lines). The United Air Lines name dates from 1931.
