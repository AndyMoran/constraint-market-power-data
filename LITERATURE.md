# Literature review

For: anyone reviewing the plan who wants to know what has been done before, what this project borrows, and where it differs. Written against plan v1.8; the changes in §7 are folded into v1.9. Not revised since: where it describes the plan, `PLAN.md` governs.

Searched 28 November 2026. Every source below was opened or its record checked on that date; anything not checked is marked PROVISIONAL. Section 7 lists what the review changes in the plan.

---

## 1. Measuring structural market power: from HHI to pivotal suppliers

**The point.** In electricity, concentration indices such as HHI predict market power poorly. Pivotal-supplier measures, which ask whether demand can be met without a given firm, predict it better. This project uses the second kind.

- **Sheffrin (2002)**, California ISO, *Predicting Market Power Using the Residual Supply Index*, FERC Market Monitoring Workshop, 3–4 December 2002. Introduces the Residual Supply Index (RSI): can the residual supply, without this supplier, meet demand? CAISO reported it predicted price–cost markups better than HHI or a binary pivotal indicator. [CAISO](https://www.caiso.com/Documents/PredictingMarketPowerUsingResidualSupplyIndex_AnjaliSheffrin_FERCMarketMonitoringWorkshop_December3-4_2002.pdf)
- **Newbery (2008)**, *Predicting market power in wholesale electricity markets*, EPRG Working Paper 0821 (also EUI RSCAS 2009/03). Explains why HHI misleads when demand is inelastic, and examines the RSI's theoretical basis. Finds it most useful for a single dominant supplier, and suggests defining the RSI over flexible output. [EPRG](https://jbs.cam.ac.uk/wp-content/uploads/2023/12/eprg-wp0821.pdf)
- **CAISO, *Analysis of Structural System-Level Market Power* (May 2019).** Uses the RSI in local market power mitigation and varies its supply and demand inputs and the number of pivotal suppliers. A precedent for reporting the RSI under several input definitions, as the plan does with V0–V2. [CAISO](https://www.caiso.com/Documents/SystemMarketPowerAnalysis-May6-2019.pdf)
- **PJM's Three Pivotal Supplier (TPS) test.** PJM caps offers when a supplier is one of three or fewer that are jointly pivotal for a transmission constraint. FERC upheld the test in 2009. PJM's Market Monitor has argued that units can exercise market power even when they pass it. [FERC, EL21-78](https://www.ferc.gov/news-events/news/commissioner-clementss-partial-dissent-pjm-interconnection-llc-docket-no-el21-78)
- **Bushnell, Harvey, Hobbs and Oren (2013)**, CAISO Market Surveillance Committee, *Report on the Appropriateness of the Three Pivotal Supplier Test and Alternative Competitive Screens*. Found no compelling reason to change the three-pivotal-supplier screen. [CAISO](https://www.caiso.com/Documents/Report-Appropriateness-ThreePivotalSupplierTest-AlternativeCompetitiveScreens.pdf)

**What this project borrows.** The RSI, as a structural screen rather than proof of conduct; and the practice of reporting it under more than one definition of supply. The TPS test suggests a sensitivity: two or three portfolios jointly pivotal, not only one (§7).

## 2. Transmission constraints create local markets

**The point.** A constraint cuts a large market into smaller ones, where fewer firms compete. Firms may also influence whether constraints bind.

- **Borenstein, Bushnell and Stoft (2000)**, "The Competitive Effects of Transmission Capacity in a Deregulated Electricity Industry", *RAND Journal of Economics* 31(2): 294–325. A firm may restrict output to congest transmission into its area of dominance; small transmission investments can yield large gains in competition. (v1.3 merged this with a separate Borenstein–Bushnell–Wolak paper.) [RePEc](https://econpapers.repec.org/RePEc:rje:randje:v:31:y:2000:i:summer:p:294-325)
- **Graf and Wolak (2025)**, *Measuring Market Power in Network-Constrained Markets*, NBER Working Paper 34272. Producers can exercise market power by changing the extent to which constraints bind; the location of a firm's capacity sets the size and direction of its effect on prices. [NBER](https://www.nber.org/papers/w34272)

**What this project borrows.** Firms may cause the constraints that give them leverage, so a definition of "near-limit" that dispatch cannot change is preferable. The plan's day-ahead forecast does this, at the cost of not observing real-time binding.

## 3. GB: regulation and evidence

**The point.** GB has studied constraint market power since at least 2009. But its one constraint-specific licence condition covers bids to reduce output on the export side, not offers on the import side, which is where this project's primary group sits.

- **Ofgem (2009)**, *Market power concerns: initial policy proposals*, and **LECG (2009)**, its response for Ofgem. LECG separated three problems: market power in the Balancing Mechanism for import constraints, for export constraints, and arbitrage between forward trades and the Balancing Mechanism. [Ofgem](https://www.ofgem.gov.uk/sites/default/files/docs/2009/03/market-power-concerns--initial-policy-proposals.pdf); [LECG](https://www.ofgem.gov.uk/sites/default/files/docs/2009/05/lecg--response-to-market-power-concerns_0.pdf)
- **The Transmission Constraint Licence Condition (TCLC), Standard Licence Condition 20A.** Ofgem's 2024 guidance applies it to bids that reduce export during a constraint period, not to offers. Enforcement has all been on that side:
  - SSE Generation, Foyers pumped storage, £9.78 million (2023);
  - EP SHB, South Humber Bank gas, £23.63 million for excessive bid prices, October 2019 – May 2021;
  - Drax, Cruachan, compliance engagement over bids at about −£60/MWh;
  - an open investigation into Moray Offshore Windfarm (East).

  [TCLC guidance, June 2024](https://www.ofgem.gov.uk/sites/default/files/2024-06/TCLC_guidance_10June24.pdf); [SSE notice](https://www.ofgem.gov.uk/publications/notice-penalty-sse-generation-limited); [EP SHB notice](https://www.ofgem.gov.uk/publications/notice-penalty-ep-shb-limited)
- **The Inflexible Offers Licence Condition (IOLC), Standard Licence Condition 20B**, in force from October 2023. It covers offers, but only from units with a minimum zero time over 60 minutes that revise PN to zero within the day. It is not tied to constraints. Ofgem reviewed its effects in *Ofgem's response to balancing costs in winter 2024 to 2025* (November 2025). [Decision](https://www.ofgem.gov.uk/sites/default/files/2023-08/Final%20IOLC%20Decision.pdf); [Winter review](https://www.ofgem.gov.uk/policy/ofgems-response-balancing-costs-winter-2024-2025)
- **Intini and Waterson (2023)**, "Strategic behaviour by wind generators: An empirical investigation", *International Journal of Industrial Organization*. Evidence of strategic bidding by GB wind behind constraints, on the export side. [Warwick](https://wrap.warwick.ac.uk/174770/1/1-s2.0-S0167718723000292-main.pdf)
- **Modo Energy**, case study of Peterhead and South Humber Bank on 26 January 2022: two gas plants on opposite sides of the SSE–SP boundary redispatched in opposite directions. An industry illustration, not peer reviewed. [Modo](https://modoenergy.com/research/locational-transmission-constraints-ccgt-peterhead-rema)

**What this project borrows, and where it differs.** The GB evidence and enforcement concern the export side. No study found here measures structural pivotality on the import side of a GB constraint. The plan's §8 had treated pivotality findings as close to alleging a TCLC breach. For an import group, that is wrong: the TCLC does not apply to offers. The disclosure rule stands for other reasons (§7).

## 4. Redispatch gaming

**The point.** Where congestion is managed by paying units to move inside a single price zone, firms can profit from it without classic market power, by positioning beforehand.

- **Hirth and Schlecht (2019, 2020)**, *Market-Based Redispatch in Zonal Electricity Markets*, ZBW working papers. Firms anticipate the redispatch market and bid strategically in the zonal market ("inc-dec gaming"). The 2019 version is subtitled "inc-dec gaming as a consequence of inconsistent power market design (not market power)". [RePEc](https://econpapers.repec.org/RePEc:zbw:esprep:194292)
- **EPRG Working Paper 2501 (2025)**, *The inc-dec game and how to mitigate it*. Author not recorded here (PROVISIONAL). [EPRG](https://www.jbs.cam.ac.uk/wp-content/uploads/2025/01/eprg-wp2501.pdf)

**What this project borrows.** GB's Balancing Mechanism is pay-as-bid redispatch inside one national price zone. A unit's PN sets its offer headroom, and PN is chosen before dispatch, possibly with redispatch in mind. So offered headroom measures what units chose to make available, not what they could provide. This belongs among the plan's confounders (§7).

## 5. Storage and market power

**The point.** Storage can discipline incumbents, but who owns it matters.

- **Andrés-Cerezo and Fabra (2023)**, "Storing power: market structure matters", *RAND Journal of Economics* 54(1): 3–53. Market power distorts both how storage is used and investment in it; vertical integration between storage and production gives the worst outcome for consumers and welfare. [RePEc](https://econpapers.repec.org/RePEc:bla:randje:v:54:y:2023:i:1:p:3-53)
- **Karaduman (2021)**, *Economics of Grid-Scale Energy Storage in Wholesale Electricity Markets*, MIT CEEPR WP 2021-005. A structural model of South Australia: ignoring storage's own price impact biases estimates, and incumbents respond to storage entry. [CEEPR](https://ceepr.mit.edu/workingpaper/economics-of-grid-scale-energy-storage-in-wholesale-electricity-markets)

**What this project borrows.** A battery owned by the same parent as a gas plant does not discipline it. Under the RSI, a portfolio's own batteries already sit in its own capacity, not its rivals'. That holds only if portfolios are built across technologies, which the plan should state (§7).

## 6. GB battery skips and declarations

- **NESO, skip-rate datasets and methodologies,** including the constraint-level methodology v1.0 (15 October 2026), which builds groups from the Balancing Mechanism's constraint definitions but does not publish the unit mapping.
- **Gale et al. (2026)**, "Balancing with batteries", *Journal of Energy Storage*: simulated revenue effects of skip rates (checked in `dispatch-realisation`, ASSUMPTIONS E1).
- **`dispatch-realisation` (2026)**: public data cannot verify battery MDO declarations; this is the reason the plan counts batteries three ways.

## 7. What this review changes in the plan

1. **Correct §8.** The TCLC covers bids that reduce output in constraint periods, not offers. For SEIMPPR23, an import group, a pivotality finding is not close to a TCLC allegation. Keep the disclosure rule, but on the grounds that portfolio-level pivotality could be read as an allegation of market power under general competition law. The absence of a constraint-specific condition for import-side offers is itself worth one sentence in the write-up, as context, not a finding.
2. **Add a jointly-pivotal sensitivity,** following PJM's TPS test: the share of periods in which two or three portfolios together are pivotal.
3. **State that portfolios span technologies.** A parent's batteries and gas plant form one portfolio, so its own batteries never count as rival capacity (Andrés-Cerezo and Fabra).
4. **Add PN positioning to §7's confounders.** Offer headroom depends on PN, which units choose before dispatch, possibly anticipating redispatch (Hirth and Schlecht). Offered headroom is what units chose to offer, not their capability.
5. **Cite RSI practice for the multi-view design** (CAISO 2019), so V0–V2 read as standard input sensitivity, not an invention.

## 8. v1.3's references, checked

| v1.3 reference | Finding |
|---|---|
| Borenstein, Bushnell and Knittel (1999) / Borenstein, Bushnell and Wolak (2000) | Two different papers merged. The transmission paper is Borenstein, Bushnell and Stoft (2000), *RAND* 31(2): 294–325 |
| Joskow and Tirole (2000), *RAND* 31(3) | Not re-checked here (PROVISIONAL) |
| Sheffrin (2002) | Confirmed: CAISO presentation to FERC, 3–4 December 2002 |
| Newbery (2008), EPRG 0821 | Confirmed |
| London Economics / European Commission (2007) | Not checked (PROVISIONAL) |
| *IJEPES* (2025), behavioural indices | Not found. Nearest: Ahmad et al. (2026), *Engineering Reports* 8(10), on Pakistan; Halakou and Akbari Foroud (2020), *IET Generation, Transmission & Distribution* 14(24). Drop unless found |
| Buldyrev et al. (2010); Chaudry et al. (2008); Martinez-Mares and Fuerte-Esquivel (2012) | Gas–electricity coupling: deferred with that topic |
| Bushnell and Novan (2021) | Not checked; not needed for version 1 |
| "WattWise" revenue benchmark | Not found; Track 2 is cut |
