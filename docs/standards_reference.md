# Inspection parameters and the standards behind them

Rule pack: `rule_packs/standards_v1.json`. Every rule carries its standard, clause, limit and, where the standard defines it,
a severity. The report shows the citation next to each verdict, for example "FAIL — ADA 2010 Standards 404.2.3".
Rules marked **verify** come from secondary sources and must be checked against the official text before final submission.

## 1. Measured parameters (from the 3D reconstruction)

| Parameter | Limit | Standard / clause | Applies to | Status |
|---|---|---|---|---|
| Door clear width | ≥ 815 mm (32 in); for a pair of doors, one leaf | ADA 2010 Standards 404.2.3 | commercial | cited |
| Door / passage height | ≥ 2030 mm (80 in) | ADA 2010 Standards 307.4 | commercial | cited |
| Door handle height | 865–1220 mm (34–48 in) | ADA 2010 Standards 404.2.7 | commercial | cited |
| Walking route / aisle width | ≥ 915 mm (36 in) | ADA 2010 Standards 403.5.1 | commercial | cited |
| Habitable room height | ≥ 2.59 m (8 ft 6 in); sources say 8'6"–9' | CDA ICT Residential Sectors Zoning (Building Control) Regulations, S.R.O. 1575(I)/2019 | residential | **verify** |
| Habitable room area | ≥ 9.29 m² (100 sq ft) | same CDA regulations, minimum space standards | residential | **verify** |

## 2. Visual parameters (checked by the VLM on several frames, at least 75% agreement)

| Parameter | Faulty if | Standard / clause | Severity (NSPIRE) | Status |
|---|---|---|---|---|
| Exposed wiring | Conductor not enclosed or insulated: damaged sheathing, open port, missing cover, gap > ¼ in | HUD NSPIRE — Electrical: Conductor, Outlet and Switch | Life-Threatening (fix within 24 h) | cited |
| Trip hazard | Vertical step ≥ ¾ in (19 mm) or gap ≥ 2 in (51 mm) across the path | HUD NSPIRE — Trip Hazard | Moderate (fix within 30 days) | cited |
| Wall holes | Hole > 2 in (51 mm) across, or holes adding up to > 6 × 6 in | HUD NSPIRE — Wall, Interior | — | cited |
| Ceiling damage | Missing, broken or sagging components, holes | HUD NSPIRE — Ceiling, Interior | — | **verify** |
| Moisture | Water stains, damp patches, mould-like growth | NSPIRE Leak / Mold-like substance standards | — | **verify** |
| Door damage | Broken glass, holes, split panel, missing handle (not scuffs) | HUD NSPIRE — Door | — | **verify** |
| Exit blocked | Objects in front of the exit door | Means of egress kept clear (NFPA 101 / local fire code) | — | **verify** |
| Exit sign | Missing or not visible at the exit | Exit marking (NFPA 101 / local fire code) | — | **verify** |

## 3. How a verdict is decided

* **PASS / FAIL**: the measurement is clearly on one side of the limit, or the VLM answer agrees on at least 75% of the frames.
* **NOT ASSESSABLE**: the measurement is within ±4% of the limit, the object was not measured or seen, or the frames disagree. Missing evidence never becomes a PASS.
* **Not applicable**: the rule is for another space type (`--space residential|commercial`). ADA applies to commercial/public spaces in the USA and is used as a documented reference, not as Pakistani law. CDA residential rules do not apply to a classroom.
* **Condition rating** (RICS Home Survey style): 1 = no repair needed (PASS), 2 = defect, not serious or urgent (FAIL with Moderate/Low or no severity), 3 = serious or urgent defect (FAIL with Severe/Life-Threatening), NI = not inspected / not assessable.

## 4. First run: classroom door video (commercial)

`outputs/door_1521_pad21_v2/assessment_standards_v1/report.html`: **8 PASS, 0 FAIL, 9 NOT ASSESSABLE**, 2 not applicable (CDA).

**Door size, and why the first version was wrong.** The automatic tool traces the outer edge of the black region, which
includes the door **jamb** (about 9.5 cm per side on this door: 1.94 m outline vs 1.75 m taped leaves). Finding the
jamb–leaf line automatically was tried (edge search inside the outline, SAM's alternative masks) and did not land on the
leaf edge reliably, because the jamb and leaf are the same colour. The fix is to treat the outline as an **upper bound**:

| Check | Value | Verdict | Agrees with tape? |
|---|---|---|---|
| Clear width, automatic outline | per leaf 0.79–0.91 m (bound) vs 0.815 m | NOT ASSESSABLE (bounds straddle the limit) | yes: taped leaf gives 0.875 − 0.06 = 0.815 m, exactly the limit |
| Clear width, clicked leaf edges | 0.841 m vs 0.815 m | NOT ASSESSABLE (within ±4%) | yes |
| Height, automatic outline | 2.03–2.13 m (bound) vs 2.03 m | NOT ASSESSABLE | yes: tape 2.10 m is only 3.4% above the limit |
| Height, clicked leaf top to floor | 2.02 m vs 2.03 m | NOT ASSESSABLE (within ±4%) | yes |

The first version of this pack reported PASS for width, from the outline alone; that was an overstatement and has been
corrected. This door is genuinely borderline for ADA, and the system now says so instead of guessing.

Other NOT ASSESSABLE items: handle height and aisle width (not measured yet), door damage (frames disagreed),
and the two summary groups. Visual checks that passed: no exposed wiring, no trip hazards, no wall holes, no ceiling
damage, no damp, exit clear, exit sign visible.

## Sources

* ADA 2010 Standards: [ada.gov 2010 Standards](https://www.ada.gov/law-and-regs/design-standards/2010-stds/), [Access Board ch. 4](https://www.access-board.gov/aba/chapter/ch04/), [404.2 text](https://www.corada.com/documents/2010ADAStandards/404-2), [36 CFR Appendix D (307.4, 403.5.1)](https://law.cornell.edu/cfr/text/36/appendix-D_to_part_1191)
* HUD NSPIRE: [standards index](https://hud.gov/reac/nspire-standards), [Electrical Conductor v2.2](https://www.hud.gov/sites/dfiles/PIH/documents/NSPIRE-Standards-v2.2-Electrical-Conductor.pdf), [Trip Hazard](https://www.hud.gov/sites/dfiles/PIH/documents/NSPIRE-Standard-Trip-Hazard_20230811.pdf), [Wall, Interior](https://www.hud.gov/sites/dfiles/PIH/documents/NSPIRE-Standard-Wall-Interior_20230811.pdf)
* CDA (secondary, to verify): [CDA bylaws summary](https://primarcstudio.com/bylaws/cda-bylaws-houses-flats-plots-residentials-other-than-diplomatic-enclave/), [1993 regulation text](https://pakistanlawyer.com/islamabad-residential-sectors-zoning-building-control-regulation-1993/), [ICT Building Control Regulations](http://www.pcp.gov.pk/SiteImage/Downloads/2002(19)Ex%20Gaz-II.pdf)
* RICS: [Home Survey Standard](https://www.rics.org/content/dam/ricsglobal/documents/standards/home_survey_standard_nov_2020.pdf), [Level 1 description](https://www.rics.org/content/dam/ricsglobal/documents/standards/description_of_the_rics_home_survey_level_1.pdf)
