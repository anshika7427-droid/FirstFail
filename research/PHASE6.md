# FirstFail · Phase 6 | Final evaluation

**Keep Any failure as the default.** Across the 54 final cycles that contained a failure, the five-run planner reduced the average share of runtime until the first failure from 11.963% to 11.244%. Most cycles tied. The difference came mainly from two cycles. The optional Pass → fail mode helped on average when the goal was to catch a test that previously passed.

## Reproduce the results on Windows

Extract the contents of this ZIP into the existing FirstFail folder. Place phase6.py, phase6_replay.py, phase6_report.template, phase6_plan.md and phase6_lock.json alongside phase5.py. Merge tests and reports. The original scripts stay unchanged. The included HTML opens offline before running Python.

Use the active virtual environment in PowerShell.

```powershell
Set-Location D:\FirstFail
python .\phase6.py
python -m unittest discover -s tests -v
Start-Process .\reports\phase6\FirstFail_Final.html
```

There are no new package requirements. If you are starting from a clean extraction of all six packages, install the existing dependencies with `python -m pip install -r requirements-phase3.txt` and generate the Phase 2 feature table with `python phase2.py` before running the full suite.

The evaluation checks the original source files, the dataset, the plan and the scoring code against phase6_lock.json. Windows and Linux line endings are treated equally. If the check identifies a changed file, preserve your work and reproduce this experiment in a separate folder with the original packages. Re-running the experiment regenerates reports/phase6 and reproduces the same comparison. It does not create a new independent test.

## How to read the results

The final period contains 71 cycles and 4,903 first executions. Of the 266 failures, 120 followed a failure, 142 followed a pass and 4 were the first recorded appearance of their test.

| Goal | Baseline | Matching cycles | Baseline mean | Planner mean | Earlier / tied / later |
| --- | --- | ---: | ---: | ---: | ---: |
| Any failure | Previous failures first | 54 | 11.963% | 11.244% | 7 / 44 / 3 |
| Pass → fail | Previous passes first | 22 | 25.528% | 16.957% | 7 / 11 / 4 |

Both rows use the same tests. Their matching cycles differ, so compare the two means **within each row**. For each qualifying cycle we add the durations through the end of the first matching test, divide by the time for all retained tests in that cycle and multiply by 100. Each qualifying cycle has equal weight. A missing match contributes no timing value. A pass-to-fail transition alone cannot establish a new software defect.

**Try three examples in the report.**

1. Choose Any failure and select cycle 327. The same test, 120375, failed in both queues. FirstFail moved it from position 13 to 4. Elapsed time fell from 193,450 to 41,381 units, or from 22.97% to 4.91% of that cycle.
2. Select cycle 345. FirstFail moved the first failure from position 48 to 49. The wait increased from 36.26% to 38.41%. This is the largest delay for the primary goal.
3. Switch to Pass → fail and select cycle 295. For this goal the wait fell from 95.35% to 12.86%. Switch back to Any failure and select cycle 295 again. Both queues found a failure on the first test. That first failure was a repeat.

## Why the final wait is higher than on validation

Failures were less frequent in the later period. The failure rate fell from 1,244 out of 4,751 executions (26.18%) to 266 out of 4,903 (5.43%). The mix of tests and failures changed. This makes it harder to interpret a direct comparison between the validation mean of 3.192% and the final mean of 11.244%. The fair comparison for performance is between schedules on the same cycles.

**How much should we trust the advantage?** For Any failure, the difference of 0.719 percentage points stayed positive when each qualifying cycle was omitted in turn. Yet cycles 327 and 334 together account for 87.6% of the net gain. The two median waits were close, 1.436% for the baseline and 1.427% for FirstFail. For Pass → fail the difference was 8.571 points on just 22 qualifying cycles. These are descriptive results from one project. Every planned test still runs. No production build-time savings were measured.

## How the ML work fits

Logistic regression, a decision tree and a random forest were fitted on cycles 1–211 using the seven historical features from Phase 2. Their scheduling scores use estimated failure probability divided by estimated duration. On the final Any failure comparison their respective mean waits were 22.74%, 27.17% and 21.76%.

The default planner is a transparent rule selected in Phase 5. It puts previous failures first, then sorts within each group by a smoothed recent failure rate divided by the last known duration. It uses at most five previous appearances of each test. The optional mode prioritizes previous passes. The trained models remain benchmarks. A separate threshold of 0.50 is used only to report classification metrics.

## What the package preserves

- **phase6_plan.md** records the questions, fixed policies, scoring and reporting decisions before the final run.
- **phase6_replay.py** builds historical inputs across the split, verifies development parity with Phase 2, reproduces Phase 5, and evaluates both goals using the existing planner and scoring functions.
- **phase6.py** writes the offline report and audit files. The template is an input to this script.
- **reports/phase6** contains the report, counts.csv, comparison.csv, cycles.csv, paired.csv, classification.csv and environment.json. A positive gain means the baseline needed a larger share of runtime. The paired table shows how the mean changes if one cycle is omitted from the summary.
- **tests/test_phase6.py** adds ten checks for chronology, first attempts, complete schedules, scoring, data boundaries and reproduction.

**Cycles 282–352 have now been evaluated.** Future changes to the ranking method need fresh cycles or a separate project for an independent assessment. A backend can serve the existing planner without changing the method. Keep current verdicts and actual durations out of every scheduling request.
