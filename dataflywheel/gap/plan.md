# Can a trained 27B come close to Opus? Fixed before the run

Written on 25 December 2026, before the 27B was trained and before the judge saw any page of the 27B.

## Question
Does training Qwen3.8-27B once on the 802 safe pages bring it close to Opus on real hard pages?

## Why the code checks can't answer it
On 108 hard pages that Opus has read, Opus itself passes the code checks on only 42 (39%). The untrained 27B, with rules and checks, passes 37 of its 100 real hard pages. The checks mark many good pages, for example for merged cells or for a color put into words. So they are reported, but they don't decide.

## Pages
The 100 real hard dev pages, without 3 Spanish ones and without 4 that were used to write Opus's instructions: **93 pages from 26 document families** (`pages.json`). None of these families was trained on.

## Readers
| Reader | What it gets |
|---|---|
| Untrained 27B | Page picture, stored words, draft, rules, spec files and code checks with at most two corrections |
| Trained 27B | The same, after 3 passes over the 802 pages |
| Opus | Its own tested instructions, first try, without the correction that its judge asks for. The 27B gets no help from another model either |

Both 27B versions run with the normal weights (BF16), so only the training differs. The earlier 27B numbers came from the FP8 version.

## Judge
The same judge for all three: Sonnet with the instructions, pictures and look-up of the Opus run, frozen in `gap/home/src`. It isn't told who made the page. A page is wrong when it has at least one serious error in words, numbers, completeness, order, table grid or table cells, or when there is no answer. Heading levels don't count, because the 27B was never asked for them.

## Pass mark
1. **Close to Opus:** the trained 27B has serious errors on at most 10 of 100 pages more than Opus.
2. **Promising, more varied training pages are worth it:** training closes at least half of the gap between the untrained 27B and Opus, beyond chance (one-sided sign test, 5%).
3. **Otherwise stop.**

## Order
1. After the 300 Opus pages: judge the 93 saved answers of the untrained 27B (FP8). If they are already within 10 of 100 pages of Opus, no training is needed and Colab stays off.
2. The Colab cell: untrained 27B, training, trained 27B, on dev, test and the real hard pages.
3. Opus reads the pages of `opus_list.csv` that are still missing.
4. The judge looks at all three, then `python gap/judge.py report`.

## Also reported
Dev and test pages with a wrong table, before and after training, in totals only for test. Real hard pages that pass the code checks.

## Limits
- The judge is a Claude model and so is Opus. It may be kinder to its own family. So the person looks at 20 pages where the judge sees a difference, without knowing who read them.
- The 27B's rules were written after errors on dev pages, and the 93 pages come from dev families. That can favor both 27B versions a little.
- The judge also counts a color or arrow that isn't put into words. Opus was told to do that, the 27B was not. The report also gives errors in words, numbers and tables alone.
- 93 pages: a difference under about 10 pages can be chance.
- Opus's answers are only compared. None is used for training.
