# FirstFail · Phase 4 | Comparing three models

**Should FirstFail switch to a random forest?** Keep previous failures first as the default for now. The forest had the best average time to the first failure, but a single cycle changed which strategy came out ahead. This guide shows how to reproduce that finding.

## Run on Windows

Extract the contents of the Phase 4 ZIP into the existing FirstFail folder. Merge the tests and reports folders. Keep phase4.py and phase4_report.template directly beside phase3.py. The ZIP includes the reference results, so you can open the report before training.

From your active virtual environment in PowerShell, run these commands.

```powershell
Set-Location D:\FirstFail
Get-Item .\phase1.py, .\phase2.py, .\phase3.py, .\phase4.py
python .\phase4.py
python -m unittest discover -s tests -v
Start-Process .\reports\phase4\FirstFail_Comparison.html
```

If phase3.py is missing, extract the Phase 3 package into the same folder first. If scikit-learn is missing, run `python -m pip install -r requirements-phase3.txt`. If the feature table is missing or stale, run `python phase2.py` before Phase 4. This experiment uses the same dependencies as Phase 3. Running it again replaces only the generated files under reports/phase4.

## Start with one real test

Open **Follow the decision tree** in the report. Look at test 113234 before cycle 220. The test had already run 184 times. It had failed on the last 67 appearances, including the previous cycle. All three models saw the same seven historical inputs.

| Model | How it estimated the chance of failure | Estimate |
| --- | --- | ---: |
| Logistic regression | It multiplied each processed input by a learned weight. The streak alone added 16.35 to the score. Converting the total score to a probability gave a value close to 1. | Over 99.99% |
| Decision tree | It followed two questions to a group of 29 training examples. Five failed, giving 5 ÷ 29. | 17.24% |
| Random forest | It averaged the probabilities from 160 trees trained on different samples. The trees could consider different inputs at each split. | 80.91% |

The single tree first asked whether the test failed within the last 1.5 cycles. Yes, it failed one cycle ago. It then asked whether the test had run at most 178.5 times. No, it had run 184 times. That path ended there, so this tree never asked how long the failure streak was. The thresholds are halfway between integer counts.

**The test failed.** Logistic regression ranked it first and waited 41,606 duration units to see the failure. The previous-failures rule ran three shorter tests. The third test failed, giving feedback after 6,453 units. This is why we measure elapsed test time as well as how often the first test fails.

## How the comparison works

1. **Learn from the past.** Fit on 12,606 rows from cycles 1–211. Keep the first execution of each test per cycle. Learn missing-value replacements from training examples and record flags for missing features. Only logistic regression scales the inputs. Tree splits use the original units.
2. **Predict before each run.** Score 4,751 rows from cycles 212–281. The fitted models stay fixed. Earlier completed cycles can update the history used for later predictions. The current verdict and actual duration stay out of the inputs.
3. **Choose an order.** Each model ranks tests by failure probability or by that probability divided by estimated duration. Larger scores run first. For example, a test with probability 0.60 taking 2 seconds scores 0.30 per second. One with probability 0.90 taking 30 seconds scores 0.03 per second. The duration-based policy picks the shorter test. Three existing rules provide comparison points, making nine orders in total.
4. **Replay each order.** Add the actual test durations through the end of the first failed test. Divide by the total duration of the cycle and multiply by 100. Lower is better. Each failing cycle has equal weight. All tests remain scheduled. Cycles 212 and 243 passed completely, so they contribute to classification only.
5. **Check the conclusion.** Leave each failing cycle out of the timing summary once. The report keeps the original predictions and changes only which cycles contribute to the comparison. This checks how much the conclusion depends on any one cycle.

## Try the switch in the report

| Mean share of runtime until the first failure | Previous failures first | Forest probability ÷ estimated duration |
| --- | ---: | ---: |
| All 68 failing cycles | 3.60% | 3.50% |
| Cycle 227 alone | 30.08% | 7.95% |
| Other 67 failing cycles | 3.21% | 3.43% |

Select **Without cycle 227**, then switch back to **All cycles**. The forest earned a large advantage in cycle 227. Across the full set, the forest found a failure earlier in 16 cycles, tied in 16 and was slower in 36. Its median wait was 1.01% compared with 0.45% for the rule. Keep cycle 227 in the main result. Removing it temporarily explains why the average alone is a weak reason to change the default.

For yes/no prediction at a 0.50 threshold, logistic regression had the highest F1 score (0.562). F1 balances precision and recall. The threshold plays no part in choosing the run order. A test with a low predicted probability still runs.

These are historical replays for one project. They assume independent tests running one at a time and exclude retries. They cannot establish the wall-clock savings in a live pipeline with parallel workers. **Cycles 282–352 remain reserved** for a final evaluation after choosing the strategy and evaluation method.

## Find the implementation

| Function in phase4.py | What to look for |
| --- | --- |
| fit_models | Reuses Phase 3 logistic regression. The single tree has depth at most 5 and at least 25 training rows per leaf. The forest uses 160 trees, depth at most 8 and at least 10 rows per leaf. Both use seed 42. |
| compare | Reuses Phase 3 ranking and scoring, keeping each baseline once. |
| explain | Rebuilds the logistic score, traces each tree question and collects the individual forest estimates. |
| sensitivity | Recomputes the two mean waits after omitting each failing cycle in turn. |
| tree_parameters and score_export | Save the fitted tree and forest to JSON and reproduce their predictions without retraining. |

The **reports/phase4** folder contains the interactive HTML, comparison.csv for nine policies, classification.csv for the three models, predictions.csv for each test, cycles.csv for each schedule, sensitivity.csv for the omission check and worked_example.json for the trace. The three remaining JSON files hold fitted model parameters. The test suite checks that their predictions match the fitted models.

The reference run used Python 3.12 and scikit-learn 1.8.0. The original ABB Paint Control data and attribution are in the Phase 1 package.
