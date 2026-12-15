# Hook test with one shooter: options and the clauses that change

**Status:** input to a decision, not a decision. Pre-registration v0.5 is still a draft and nothing has been measured. This file lays out what one shooter costs in power and time, and lists every clause in the pre-registration, the checklist and the permission template that assumes six shooters. Ben picks the clip count (gate G3). The pre-registration is then revised as v0.6 in a separate change.

## Why this exists

[`PREREGISTRATION.md`](PREREGISTRATION.md) v0.5 has six team members each shooting three bases: 18 bases, 4 variants, 72 clips. If one person shoots everything, 72 clips may be too many, and the rules about who checks and who guesses no longer work.

## How the numbers were made

[`power_sim_solo.py`](power_sim_solo.py) reruns the section 8 simulation with the same parameters as `power_sim2.py`: baseline hook rate 25%, base spread 0.30 logit, hook spread 0.25 logit, 1,000 impressions per clip, $8 CPM, one-sided 5% within-base test (H1), seed 20260917. The only change is that the number of variants per base can be 3 or 4. Every cell has its own random stream, so a cell's value does not depend on which other cells were run.

```
cd research && uv run python power_sim_solo.py
uv run --with pytest pytest tests/test_power_sim_solo.py
```

The 18 x 4 row reproduces the registered row (0.69 / 0.91 / 0.98) to within 0.01. The script prints that check and exits non-zero if the row moves by more than 0.02.

## Options

Power of the primary test (H1) at 1,000 impressions per clip. Output of `power_sim_solo.py`, seed 20260917, 8,000 simulations per cell.

| Bases | Variants | Clips | Ad spend at $8 CPM | Power if rho = 0.3 | Power if rho = 0.4 | Power if rho = 0.5 | Working days for one person (estimate) |
|---|---|---|---|---|---|---|---|
| 10 | 3 | 30 | $240 | 0.37 | 0.56 | 0.75 | 4 to 7.5 |
| 10 | 4 | 40 | $320 | 0.47 | 0.71 | 0.88 | 4 to 8 |
| 12 | 3 | 36 | $288 | 0.41 | 0.61 | 0.80 | 4.5 to 9 |
| 12 | 4 | 48 | $384 | 0.53 | 0.78 | 0.93 | 5 to 9.5 |
| 15 | 3 | 45 | $360 | 0.47 | 0.70 | 0.88 | 5.5 to 11 |
| 15 | 4 | 60 | $480 | 0.63 | 0.85 | 0.97 | 6 to 12 |
| 18 | 3 | 54 | $432 | 0.55 | 0.78 | 0.93 | 6.5 to 13 |
| 18 | 4 | 72 | $576 | 0.69 | 0.90 | 0.98 | 7 to 14 |

Ad spend is clips x $8 and leaves out the section 13 reserve ($200 on the current plan) and GPU scoring ($30 to $80).

**Working days are an estimate, not a simulation result.** They count planning, filming and editing one base at a time, using the step times in the shooting guide (`build_shooting_guide.py`): swipe file 30 min, plan 15, camera setup 5, shot list about 45, edit about 45. That is about 140 minutes for a 4-variant base. To scale to 3 variants, the shot list and the edit are each split as 25 minutes of body plus 5 minutes per opening (an assumption), which gives about 130 minutes. A day is 6 productive hours. The low end uses the guide's times as written. The high end doubles them, for a first solo run, reshoots and bases that fail the stimulus gate. Neither end includes buying or borrowing products, finding locations, asset-ledger work for stock footage, or the human-guess round.

### What the table shows (observations, not a choice)

- Fewer bases cost more power than fewer variants do, clip for clip. 12 x 4 (48 clips) and 18 x 3 (54 clips) both reach 0.78 at rho 0.4. 15 x 3 (45 clips) and 10 x 4 (40 clips) are within a point of each other at every rho.
- Only 15 x 4 and 18 x 4 keep power at rho 0.4 above 0.80. 12 x 4 and 18 x 3 sit at 0.78.
- No option reaches 0.80 at rho 0.3. Section 8 already prices that case at 24 bases, and it would read INCONCLUSIVE under section 10 at any size in this table.
- Working days barely move with the variant count, because most of the time per base is spent on things every variant shares: product, plan, setup, body. Dropping a variant saves money and a little filming; dropping a base saves time.
- Section 8's finding 3 ("Ten bases can only rule out a large effect") applies to both 10-base rows.

### What the simulation does not cover

- **Hook spread with one shooter.** The simulation keeps the hook spread at 0.25 logit (about 5 points at a 25% hook rate). One person's four openings may differ less than six people's. Smaller real hook differences lower power at every size, as `power_sim.py` part 4 shows for the rank test. This is unknown until data exists.
- **Which variant to drop.** At 3 variants the simulation treats the openings as interchangeable. In the study they are four named conditions (spoken, visual or motion, text, cold open), so a 3-variant design means choosing which condition to drop, and H3 then compares against three variant dummies instead of four.
- **Generality.** With one shooter, every base shares the same person, style and camera. The within-base centring still removes that from the test, but the result then describes one creator's videos, which the section 11 wording should say.

## Clauses to change

Every clause found that assumes six shooters, a team, Lucas as edit lead, or the 18 x 4 / 72-clip count. "What has to be decided" lists choices, not answers. Line numbers are as of `origin/main` at 4276bec.

### Required by the one-shooter change, whatever N is chosen

| Where | Current text (short) | Why it breaks with one shooter | What has to be decided |
|---|---|---|---|
| `PREREGISTRATION.md` header, line 5 | "Stimuli: ENTRP 490 Team 2 (six shooters, Lucas Blais as edit lead)" | Names a six-person team and an edit lead | Who is named as the stimulus producer, and whether an edit lead exists |
| `PREREGISTRATION.md` §3, shooter paragraph, line 36 | "Six team members each shoot three bases. The shooter varies only between bases, never within one, so the within-base centring ... removes any shooter effect" | There is one shooter and no between-base shooter variation. The centring argument still holds, but the sentence describes a design that no longer exists | Replace with a one-shooter statement: the same person shoots every base, so shooter is constant and cannot confound the within-base comparison; say that results describe one creator's videos |
| `PREREGISTRATION.md` §3a "Openings are original", line 50 | "All four openings (frames 1 to 90) are filmed by the shooter" | Still true with one shooter; changes only if the variant count changes | Keep, or change "four" if a 3-variant design is chosen |
| `PREREGISTRATION.md` §7a, line 108 | "Who guesses: every team member, plus Phase 2 interviewees ... Nobody guesses on a base they shot." | If the one shooter guesses, they are excluded from every base, so the rule removes them entirely. If the team is no longer involved, "every team member" may be an empty or unwilling pool | Who guesses (named roles, not "every team member"); a minimum number of guessers per base; whether the shooter is excluded entirely (the rule's current effect) or the rule is reworded to say so |
| `PREREGISTRATION.md` §13 Roles, line 184 | "each of the six team members shoots three bases and grants written permission ... Lucas is edit lead and checks every shooter's first base before they shoot the rest ... Every team member takes part in the human-guess round" | All three sentences assume the team | Who shoots, who (if anyone besides the shooter) reviews the first base, who grants permission, who guesses |
| `PREREGISTRATION.md` §13 Timeline, line 183 | "stimuli produced, then scoring and freeze in one day" | Production time now depends on one person; see the Options table | Whether to state an expected production window |
| `PRE-FREEZE-CHECKLIST.md` 1.5, line 15 | "Each of the six shooters has signed CLIP-PERMISSION.md ... Six signed copies" | One shooter. If the shooter is Ben, he is both grantor and investigator, and the form adds nothing for his own footage | One signed copy, or a written note that the investigator shot everything; releases from anyone else who appears on camera still apply (§15, checklist 3.3) |
| `PRE-FREEZE-CHECKLIST.md` 3.2, line 36 | "Lucas has checked each shooter's first base before they shoot the other two ... Six first bases signed off" | One shooter, one first base, and "the other two" assumes three bases each | Whether a second person still checks the first base before the rest are shot (and who), or the stimulus gate on the first base replaces the human check |
| `PRE-FREEZE-CHECKLIST.md` 3.3, line 37 | "Lucas confirms per base" (bystanders, restricted categories) | Assumes Lucas reviews every base | Who confirms; whether a self-check by the shooter is acceptable |
| `PRE-FREEZE-CHECKLIST.md` 2.5 and 3.1, lines 29 and 35 | "Rule sent to all shooters", "Every shooter has the stimulus spec ... Spec sent" | Nobody to send to if the shooter is the investigator | Reword as "shooter has read" or drop |
| `PRE-FREEZE-CHECKLIST.md` 4.1, line 45 | "Nobody ranks a base they shot; interviewees agree first (§7a)" | Mirrors §7a | Follows the §7a decision |
| `CLIP-PERMISSION.md`, lines 3, 9, 13, 17 | "One copy per shooter", "three base videos, four hook variants each", "Other team members ... rank the clips" | Per-shooter template sized for three bases; assumes a team of guessers | Base count per shooter; who ranks; whether the form is needed at all if the investigator shoots everything |
| `build_shooting_guide.py` (source of `SHOOTING-GUIDE.pdf`), lines 143-162, 397-402 | Team roster, "Lucas approves every Base Card", "Each shooter films 2 Persona C bases and 1 Persona B base", base numbers assigned to six people | Team workflow and base allocation | Whether the guide is reissued for one person, including the Persona B/C mix across all bases |

### Required only if the clip count changes (any option other than 18 x 4)

| Where | Current text (short) | What changes |
|---|---|---|
| `PREREGISTRATION.md` §3, line 32 | "18 base videos ... 4 opening variants each, 72 clips" | New counts |
| `PREREGISTRATION.md` §3, line 34 | "across four conditions: spoken hook, visual or motion hook, text on screen, and cold open" | 3-variant only: which condition is dropped |
| `PREREGISTRATION.md` §4, lines 58 and 65 | "72 ad sets", "All 72 ad sets" | New count |
| `PREREGISTRATION.md` §7 H3, line 98 | "four variant-type dummies" | 3-variant only: three dummies |
| `PREREGISTRATION.md` §7a, line 109 | "watch the four variants ... and rank them" | 3-variant only |
| `PREREGISTRATION.md` §8, lines 114-137 | Table, "Chosen design: 18 base videos, 4 variants each, 72 clips", "costs about $580", "90% power" | New chosen row and its power; add `power_sim_solo.py` to the list of simulation scripts |
| `PREREGISTRATION.md` §11, line 157 | "one pre-registered test of 18 short videos with 4 openings each" | New counts, and "made by one creator" |
| `PREREGISTRATION.md` §12, lines 168 and 170 | "all 72 clips passing", "all 72 clips scored" | New count |
| `PREREGISTRATION.md` §13, line 181 | "about $580 for 72 clips" | New spend |
| `PRE-FREEZE-CHECKLIST.md` 2.2, 2.4, 3.4 | "$580", "72 ad sets", "All 72 clips" | New counts |
| `validate_stimuli.py` lines 48-49, 371 | `VARIANTS = ("spoken", "visual", "text", "cold")`, `--bases` default 18 | 3-variant: drop one name; any change: new default |
| `hook_test_analysis.py` lines 101-164 | Imports `VARIANTS`; errors on a base without "all four variants" | 3-variant: follows `validate_stimuli.VARIANTS`; message wording |

### Already stale, independent of the solo change

| Where | Issue |
|---|---|
| `PRE-FREEZE-CHECKLIST.md` line 5 | Cites pre-registration v0.4; current is v0.5 |
| `PRE-FREEZE-CHECKLIST.md` 1.1 | Refers to v0.3 and PR #2 |
| `CLIP-PERMISSION.md` line 7 | Cites pre-registration v0.4 |

### One new risk worth a clause (not in the current text)

If the one shooter is also the investigator, the person writing the hooks knows the hypothesis and can run the model. Section 6 says scores are produced blind to performance data, but nothing stops scoring a draft and reshooting the openings the model dislikes, which would bend the stimuli toward the model. A possible clause: no TRIBE v2 or content-model scoring of any stimulus until all bases have passed the stimulus gate. Whether to add it is part of the v0.6 decision.

## What Ben decides at G3

1. Bases and variants per base (a row of the Options table, or another size run with `uv run python power_sim_solo.py --bases N --variants K`).
2. If 3 variants: which opening condition is dropped.
3. Who reviews the first base (checklist 3.2), who guesses (§7a), and whether the no-scoring-before-gate clause is added.

The v0.6 revision (task B1.2) applies those answers to the clauses above.
