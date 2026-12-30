# FirstFail · Phase 2

**What could FirstFail know before it ran test 115189 in cycle 33?** This lesson turns previous results into seven numbers that a machine learning model can use. There is no training yet.

## Run it

Open the Phase 1 folder containing phase1.py. Copy the contents of this ZIP into that folder. The new phase2.py goes beside phase1.py, and tests/test_phase2.py goes beside tests/test_phase1.py. This addition uses the same Python environment and pandas.

With the virtual environment active, run these commands in PowerShell.

```powershell
python -m unittest discover -s tests -v
python phase2.py
```

Expect 15 passing tests, 17,357 rows and 7 features. The script writes reports/phase2/features.csv. Running it again refreshes this generated file. The Phase 1 replay remains unchanged.

## A worked example

In the Phase 1 replay, cycle 33 has 61 tests and 2 failures. Test 115189 was the first test under the previous-failures-first rule. Its history explains the decision.

| Cycle | What we know when planning cycle 33 |
| --- | --- |
| 31 | Test 115189 passed. We record 0. |
| 32 | It failed. We record 1. |
| 33 | Its outcome is still hidden while we compute the features. |

The five-run window has only two earlier results. We divide by two because we observed two attempts. Counting the missing three as passes would give a misleading 20%. The correct historical rate is 1 / 2 = 50%. This statistic describes past runs. It does not predict the probability of the next failure by itself.

| Input feature | Value before cycle 33 | Meaning |
| --- | ---: | --- |
| last_verdict | 1 | Most recent retained outcome, where 1 means failure |
| failure_rate_5 | 0.50 | Fraction of failures in up to five previous appearances |
| failure_rate_10 | 0.50 | Same calculation over up to ten earlier appearances |
| consecutive_failures | 1 | Unbroken run of failed appearances immediately before this one |
| cycles_since_failure | 1 | Current cycle number minus the most recent cycle in which the test failed |
| execution_count | 2 | Number of earlier retained executions for the test |
| estimated_duration | 15420 | Last retained duration in the original dataset's units |

Only after recording those inputs do we reveal the answer. Test 115189 failed in cycle 33. This result becomes history when we prepare cycle 34.

## Read the code in order

1. **prepare** comes from Phase 1. It sorts by cycle and row ID, keeps one execution per test in each cycle, and shifts the prior duration and result forward by one appearance. We retain the first recorded attempt for consistency. Same-cycle repeats might be retries.
2. **history.setdefault(test, [])** gives each test its own list. The test's first appearance starts an empty list.
3. **recent_rate** uses the last five or ten entries. Averaging zeroes and ones gives a fraction of failures. If the list is empty, the rate stays unknown.
4. **features** captures the seven inputs. A test with no history has zero prior appearances and zero consecutive failures. Its previous outcome, duration and rates are missing. A test that has never failed also has no observed gap since a failure.
5. **rows.append** attaches the current Verdict separately. Using that value to build the features would let the model see the answer during training. This mistake is called data leakage.
6. **past.append** and the streak update happen last. Since each test appears once per retained cycle, they can only affect that test in a later cycle.

## Try the next cycle

Predict the new five-run failure rate and streak by hand. Then run the following.

```powershell
python phase2.py --cycle 34 --test-id 115189
```

You should see 66.67% and two consecutive failures. Try the same command with cycle 31 to see how a test with no earlier history is handled.

## Preparing for training

| Cycles | Role | Rows in this file |
| --- | --- | ---: |
| 1–211 | Train a future model | 12,606 |
| 212–281 | Compare approaches and tune them | 4,751 |
| 282–352 | Reserve for the final evaluation | 0 |

This is a proposed chronological split of the Phase 1 development data. It assumes each earlier cycle finishes and reveals its results before the next cycle starts. Completed validation cycles can therefore supply history for later validation cycles. No model fitting or tuning uses the final 71 cycles.

For Phase 3, select only the seven columns in FEATURES as model inputs. Use Verdict as the target. Cycle, Name and split are bookkeeping columns. Fit any missing-value handling on the training partition alone. Compare the model against the three Phase 1 rules on exactly the same validation cycles. The Phase 1 figure of 2.18% summarises the full development period and should not be compared directly with a validation-only result.
