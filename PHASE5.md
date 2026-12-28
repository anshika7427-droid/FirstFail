# FirstFail · Phase 5 | A test planner with two goals

A test that has failed 67 times in a row may fail again. Finding that failure quickly gives a fast warning. A developer who already knows about it might care more about a test that passed last time and now fails. FirstFail lets you choose which signal matters before the run.

## Run the project on Windows

Extract the contents of the Phase 5 ZIP into your existing FirstFail folder. Merge the tests and reports folders. Keep phase5.py, phase5_report.template, prioritize.py and the phase5_example folder directly beside phase4.py. The earlier source files stay unchanged.

Use your active virtual environment in PowerShell.

```powershell
Set-Location D:\FirstFail
python .\phase5.py
python -m unittest discover -s tests -v
Start-Process .\reports\phase5\FirstFail_Planner.html
```

If Python cannot find the script, check whether extraction created an extra folder with `Get-ChildItem -Recurse -Filter phase5.py`. If the Phase 2 feature table is missing or stale, run `python phase2.py` first. The Phase 3 requirements cover this phase too. The reference run used Python 3.12 and scikit-learn 1.8.0.

## Start with cycle 252

1. Open the planner, leave **Any failure** selected and look at the first two tests. Both previously failed. Test 112180 is short. Test 113234 has failed on all five recent runs.
2. Click **Reveal outcomes**. Test 112180 passed. Test 113234 failed at rank 2. The planner used (1,000 + 41,606) ÷ 1,868,029 = **2.28%** of runtime. The old rule took **6.46%**.
3. Choose **Pass → fail** and reveal the same cycle. This time the first match was at rank 16. The planner took **4.95%** of runtime compared with **4.35%** for its baseline. Select cycle 242 for an example where this mode helped.
4. Try cycle 212. All tests passed. A cycle with no matching failure has no waiting time to report, so it stays out of that goal’s average.

A pass-to-fail change means a test failed after its most recent recorded pass, possibly several cycles earlier. This signal alone cannot tell us whether code changed, a test was intermittent or an environment failed.

## What changed since Phase 4?

Phase 4 estimated failure probabilities with three classifiers. In Phase 5 we keep those models as benchmarks and try a transparent scheduling rule. The project now has a reusable command-line planner. It can propose an order before any current test is run.

- **Any failure** puts previously failing tests first, then previously passing tests.
- **Pass → fail** puts previously passing tests first, then previously failing tests.
- Both modes put tests with no prior result last and keep every test. A new test can fail and count for the first goal. It has no previous pass, so it cannot count for the second.

Within each group, use the last five available results for that test and the last observed duration. The score is a smoothed historical rate divided by estimated duration.

```text
smoothed_rate = (recent_failures + 1) / (recent_runs + 2)
priority = smoothed_rate / estimated_duration
```

Adding one virtual pass and one virtual failure keeps one observation from creating a score of exactly 0 or 1. This is a ranking heuristic. It does not give a calibrated probability. Higher scores go first within the group. Ties go to shorter estimates, then test name. The browser multiplies scores by 1,000 for readability.

| Demo test | Previous result | Recent failures | Duration | Priority |
| --- | --- | ---: | ---: | ---: |
| checkout | Fail | 5 of 5 | 4 | 0.2143 |
| login | Fail | 1 of 5 | 2 | 0.1429 |
| search | Pass | 2 of 5 | 3 | 0.1429 |
| profile | Pass | 0 of 5 | 5 | 0.0286 |
| new_feature | Unknown | None | Unknown | Last |

In this sample the shorter login test ranks after checkout because checkout failed much more often. Switch to the second goal and search moves to the front.

## Try a queue before running a test

```powershell
python .\prioritize.py
python .\prioritize.py --mode change
```

Use the included sample files for an explicit run with JSON output.

```powershell
python .\prioritize.py --history .\phase5_example\history.csv --tests .\phase5_example\tests.csv --cycle 6 --mode any --out .\queue-6.json
```

For your own test suite, copy the sample files and replace their contents. The history file is comma-separated with Cycle, Name, Duration and Verdict. Use a positive whole number for each earlier cycle, consistent positive time units, 0 for pass and 1 for fail. Only the first row of each test per cycle counts. The planned file contains only a Name column with unique test names. Use the same spelling in both files. The script rejects current or future history and refuses to overwrite an existing JSON file. Omit --out to print only.

The CLI produces an order. It does not run tests, resolve dependencies, cancel jobs or change a CI pipeline. Reorder only independent tests.

## Read the evidence

Phase 5 compares 11 queues. The three learned models are refitted on cycles 1–211 with the Phase 4 settings. Validation uses cycles 212–281, covering 4,751 test executions. Results from completed cycles update the next cycle’s history. Current verdicts and actual durations enter only after ranking. For a chosen goal, count all elapsed test time through the first matching failure and divide by the cycle’s total test time. Each qualifying cycle gets equal weight.

Of 1,244 validation failures, 803 followed a failure, 438 followed a pass and 3 had no earlier observation. The baseline for each goal uses the same groups as its planner and sorts by estimated duration within each group.

| Goal | Cycles | Baseline mean | Planner mean | Earlier / tied / later |
| --- | ---: | ---: | ---: | ---: |
| Any failure | 68 | 3.603% | 3.192% | 11 / 53 / 4 |
| Pass → fail | 36 | 8.925% | 7.207% | 12 / 18 / 6 |

**Recommended default for evaluation** is Any failure. Both medians were 0.451% for that goal. Leaving out any one qualifying cycle still gave the planner a lower mean, with a minimum advantage of 0.164 percentage points. The Phase 4 forest divided by duration averaged 3.498% and lost its advantage when cycle 227 was removed.

**Keep Pass → fail optional.** In cycles 247–281 it took 6.306% compared with 5.889% for its baseline. It also delays repeat failures. When judged on finding any failure, the pass-first planner took 39.87% on average.

The five-run rule was chosen after exploring this validation set, including a ten-run variant. These results can be optimistic. Omitting one cycle changes only the summary. It does not remove that cycle from later histories or test generalisation. This replay assumes serial execution, retains one attempt per test per cycle and covers one project. It cannot establish live CI savings. Keep cycles 282–352 for a separate final evaluation with the rule and metrics fixed in advance.

## Where to look in the code

| File or function | Purpose |
| --- | --- |
| prioritize.py · make_inputs | Builds a snapshot from completed histories and the list of planned tests. |
| prioritize.py · rank | Groups and scores tests. Both the CLI and the replay use this function. |
| phase5.py · queues | Builds all 11 schedules from the available inputs. |
| phase5.py · outcomes and evaluate | Defines both targets, joins actual results and scores every order. |
| phase5.py · summarize | Compares paired cycles, the two time periods and single-cycle omissions. |
| tests/test_phase5.py | Checks the data boundary, score, ordering, CLI, reference means and sensitivity. |

The reports/phase5 folder contains the offline HTML, queue_any.csv and queue_change.csv with pre-run orders, comparison.csv with summary metrics, cycles.csv with observed results and sensitivity.csv with the paired omission checks. The HTML includes results for offline replay. Use the queue exports for a result-free list. Re-running phase5.py regenerates these files.
