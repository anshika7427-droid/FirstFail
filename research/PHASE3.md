# FirstFail · Phase 3 | Logistic regression

**Question.** If a test is likely to fail but takes a long time, should we run it first?

You now have a trained model and a replay that compares five ways to answer this question. Every test still runs. The goal is to shorten the wait for useful feedback.

## Run on Windows

Copy the contents of the ZIP into the existing FirstFail folder. Place phase3.py directly beside phase1.py and phase2.py. Merge the tests and reports folders. The new files use separate names. You can open reports/phase3/FirstFail_Validation.html directly to see the included results.

With your virtual environment active in PowerShell, run the following from D:\FirstFail.

```powershell
Set-Location D:\FirstFail
Get-Item .\phase1.py, .\phase2.py, .\phase3.py
python -m pip install -r .\requirements-phase3.txt
python .\phase3.py
python -m unittest discover -s tests -v
Start-Process .\reports\phase3\FirstFail_Validation.html
```

The training script reads reports/phase2/features.csv. If it is missing, run `python phase2.py` first. Re-running Phase 3 regenerates its six output files. The template file is an input to Python. Open the generated HTML report in the reports folder.

If phase3.py is missing, use `Get-ChildItem -Path . -Filter phase3.py -Recurse` to locate a nested extraction. Move the contents of the extracted folder up to the project root. Keep your existing virtual environment.

## 1 · From Phase 2 to an ML model

For test 115189, your output showed a pass in cycle 31 and a failure in cycle 32. At the start of cycle 33 the test had only two prior appearances. Both the five-run and ten-run windows therefore contained [0, 1]. Their mean was 0.5. This is an observed proportion, not a model forecast. Failure in cycle 33 was the label, revealed after the seven inputs had been frozen.

- **X** contains the previous verdict, two recent failure rates, the failure streak, the gap since the last failure, the number of previous runs and the last known duration.
- **y** is the current Verdict. A 1 means the test failed. A 0 means it passed.
- The current duration, row ID, test ID and cycle number are excluded from X.

The model learns a weight for each processed input. Multiply each input by its weight, add the products and an intercept to get a score z. The sigmoid function converts that score into a number between 0 and 1.

```text
z = intercept + sum(weight × processed input)
p = 1 / (1 + exp(-z))
```

A larger p means the model considers that row more likely to fail. A separate ranking decision determines which test should run first.

## 2 · Read phase3.py in this order

| Function | What happens and why |
| --- | --- |
| read_data | Checks the saved Phase 2 table against the raw records and joins costs for scoring. A stale or mismatched CSV stops the run. |
| split_cycles | Allocates cycles 1–211 to training and 212–281 to validation. All tests from a cycle stay together. The final 71 cycles stay reserved. |
| fit_model | Learns medians for blank values from training rows and adds flags denoting missing values. StandardScaler puts columns on comparable scales. LogisticRegression then fits weights using labelled examples. |
| predict | Uses predict_proba to get scores for both classes. Column 1 is the estimated probability of a failure. Unknown durations use the training median for the time-aware rule. |
| order | Compares the original three rules with descending failure probability and descending probability divided by estimated duration. Test ID breaks ML ties. |
| replay | Adds durations through the first failed test and divides by the total cycle duration, then summarises these percentages. Each failing cycle has equal weight. |
| classification | Uses 0.50 for a separate yes/no check. It never uses this threshold to skip tests. |
| export_model | Saves the fitted values to JSON. The tests verify that these parameters reproduce the original validation predictions. |

The model stays fixed after cycle 211. As each validation cycle finishes, its results become available for the next cycle's historical features. This simulates making a fresh scheduling decision at the start of each cycle.

## 3 · Read the results

There are 12,606 training rows and 4,751 validation rows. All 70 validation cycles contribute to classification. The two all-pass cycles, 212 and 243, have no first failure, so 68 cycles contribute to the timing measures.

| Order | Mean share of runtime | Median share | First test failed |
| --- | ---: | ---: | ---: |
| File order | 20.11% | 7.50% | 21 / 68 |
| Shortest first | 8.66% | 1.83% | 10 / 68 |
| Previous failures first | 3.60% | 0.45% | 42 / 68 |
| ML probability | 6.78% | 2.18% | 62 / 68 |
| ML probability divided by duration | 4.23% | 0.45% | 38 / 68 |

The simple rule gives the lowest average wait. The time-aware ML rule beats that rule in 10 cycles, ties in 40 and loses in 18. Keep the simple rule as the benchmark. The 2.18% in the original Phase 1 dashboard describes a different policy over cycles 1–281. Use the recomputed figures above for this experiment.

**Try cycle 220.** Test 113234 had failed on 67 consecutive earlier appearances. The probability model picked it first, and it failed after 41,606 duration units. The previous-failures rule ran three shorter tests costing 1,844 + 2,254 + 2,355 = 6,453 units. The third test failed. The developer would have received that signal earlier.

**Try cycle 251.** Dividing by estimated duration helped here. Compare the time-aware score with the simple rule. Then visit cycle 212 to see why all-pass cycles have a blank result.

**Check the classifier.** At the 0.50 threshold, 573 of 796 alerts were correct (71.98% precision). It caught 573 of 1,244 failures (46.06% recall). F1 is the harmonic mean of those two rates, about 0.562. A missed prediction still gets tested in the replay.

## 4 · Keep the result in context

These are replayed costs on one project's history. We keep the first recorded execution of each test per cycle, assume independent tests run serially, and ignore gaps between them. A real pipeline may retry tests or use parallel workers. We have not established production savings. Two tests, 113234 and 112479, account for 44 of the 62 cycles where the probability model put a failing test first. This is one reason to test on different projects before generalising.

The next experiment could ask whether the model still helps after a long-standing failure has been fixed. Compare on validation cycles first. Keep cycles 282–352 for a single final evaluation after selecting a model and ordering rule.

## Output files in reports/phase3

- **FirstFail_Validation.html** opens offline. Switch cycles to inspect the replay.
- **comparison.csv** gives per-policy summaries. Earlier, tied and later counts use previous failures first as the reference.
- **cycles.csv** shows all 350 combinations of the 70 cycles and five policies.
- **validation_predictions.csv** holds the seven inputs, probabilities, priority scores and actual outcomes.
- **metrics.json** records the confusion matrix counts, precision, recall, F1, average precision and ROC AUC.
- **model.json** contains the learned weights and all preprocessing parameters.

The reference run used Python 3.12, pandas 2.2.3, NumPy 2.3.5 and scikit-learn 1.8.0. The source data and licence are in the original Phase 1 data folder.
