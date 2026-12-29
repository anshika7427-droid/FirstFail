# FirstFail dashboard

**Vercel browser edition**

The root vercel.json builds a standalone planner for static hosting. It stores projects and cycles in this browser on this origin. Use JSON exports to keep copies. It does not collect account credentials or GitHub tokens, upload source archives or execute user code. The full API-backed build is separate and requires a database and isolated runner. For the hosted service see deploy/README.md.



On this Windows installation, double-click **Start-FirstFail.cmd** and open [FirstFail](http://127.0.0.1:5173). If it is already running, just open the link. [API documentation](http://127.0.0.1:8000/docs) and [health](http://127.0.0.1:5173/api/health) are available locally. Keep both ports private. Sign up with a unique username and a password of at least 12 characters. Each local account has a private workspace. Sessions expire after 24 hours. Log out from the sidebar on shared computers.

## Import a project

Sign in and select **Upload ZIP** or **Connect GitHub**. Try [the multi-language ZIP](multi-language-example.zip) or [the small Python ZIP](example-project.zip). Choose a unique lowercase name, select a scheduling goal and click **Import and run**. FirstFail detects the tests, calculates the queue, runs it and records one cycle. **Run again** reuses the ZIP or retrieves the current default branch. The latest imported run shows failure output.

### GitHub

Enter owner/repo or https://github.com/owner/repo. Leave the token blank for public access. For a private project use a fine-grained GitHub token restricted to that repository with read-only Contents access. Enter it only in the web form. Select **Verify private access** to check visibility and fetch the current archive without storing credentials or running tests. Select **Import and run** separately to save a connection. The server encrypts the token for future checks. The local key is firstfail_api/.local/github.key unless FIRSTFAIL_TOKEN_KEY is configured. Protect the key and back it up separately from PostgreSQL. If a token expires, reimport under the same project name with a new token. Disconnect removes the saved source and credential. To revoke the token itself, use GitHub settings.

Automatic checks run every five minutes while the server runs. Intermediate pushes may be combined. Finish pending manual cycles before syncing. Check the project panel for errors and use **View latest imported run** when reviewing older cycles.

### Runtime selection

| Project | Behavior |
| --- | --- |
| Standard-library Python | WASI Python 3.15 discovers individual unittest cases and synchronous zero-argument functions in test*.py or *_test.py. |
| Python with requirements.txt or pytest imports | Linux Python uses pytest and installs compatible public PyPI wheels. Use ordinary package names and version constraints, one per line. No source builds, private package registries, VCS URLs, pip switches or editable installs. |
| JavaScript and TypeScript | Use *.test.js, *.spec.ts or test files under tests. Node 24 runs built-in tests including erasable TypeScript. For Jest or Vitest declare the framework and any needed transforms in package.json. npm ci uses package-lock.json when present. Otherwise the runner uses npm install. Lifecycle scripts are disabled. |
| Mixed suites | Linux runs each test file in ranked order. Each file produces one outcome including process startup. Failures include a short output excerpt. |

Linux jobs use a disposable Bubblewrap namespace with a 1 GiB memory limit, 96 tasks and 165 seconds including setup. During installation the runner can request public registry resources through a limited relay. Package names are disclosed to the respective registry. The relay shuts before tests run. Tests have no external network access. The imported ZIP limit is 5 MB, 20 MB expanded, 2,000 archive entries and 500 ranked tests or files. Omit secrets and build artifacts. ZIP uploads are retained in PostgreSQL until disconnected or replaced. Hidden files are excluded from execution. An import that fails during setup leaves the prior cycle intact.

### Runner setup

The current Windows installation uses the Ubuntu WSL distribution with Bubblewrap and a systemd user manager. On a fresh installation, install requirements-phase7.txt into the application environment, run `.venv\Scripts\python.exe install_wasi.py` and use `wsl.exe -d Ubuntu --exec python3 -I deploy/install_runner.py` from the project directory. Toolchain downloads are verified against registry digests. Run the installer under the account that will launch the service. For a Linux deployment, see [deployment and recovery](deploy/README.md). Earlier phase notes describe previous versions.

## Run a built-in suite

1. Select **New project**, give it a unique lowercase name and choose **New cycle**.
2. Select one built-in suite or **All FirstFail tests**, then select **Load built-in tests**. This replaces the test names in the form. Remove individual lines if you want a subset.
3. Choose a goal and select **Generate queue**. Optionally add a second queue for comparison.
4. Select **Run tests**. The selected order runs once. The server records individual durations and outcomes, closes the cycle and calculates replays for all saved orders. Times exclude shared test fixtures and round up to at least one millisecond.

Only trusted repository tests in tests/test_phase1.py through test_phase8.py are available. Keep the repository private and review changes to these files before running them. The subprocess runs with your Windows account permissions. One execution or discovery can run at a time, with a 100-second timeout. A failed setup or timeout leaves the cycle open.

## Older projects

Projects created before accounts were added stay unassigned until you link them locally. After signing up, replace USERNAME with your lowercase username in this PowerShell command for the existing demo.

```powershell
.\.venv\Scripts\python.exe launch.py assign demo-97603dde43 USERNAME
```

Refresh the dashboard. The command refuses to transfer projects that already have owners. You can also create a fresh example using **Load sample**.

## Local installation

The launcher uses the existing .venv and built frontend. It starts a separate PostgreSQL 19 cluster on 127.0.0.1 port 55432, creates database firstfail and uses the ff_app role. Keep firstfail_api/.local private and intact. It holds database files and generated credentials. FIRSTFAIL_DATABASE_URL overrides this selection. Ctrl+C in the launcher stops the web servers. To also stop the dedicated database run ` .venv\Scripts\python.exe launch.py stop` from this directory.

Select a chart bar to inspect a recent completed cycle. For external suites, create a project, plan a cycle and run your tests externally. In Record results, enter outcomes or select a JSON file containing one result per test. For example, a one-test queue accepts `[{"name":"login","duration_ms":25,"verdict":0}]`. Use 0 for pass and 1 for fail. Check all values before saving permanently.

See [dashboard instructions](PHASE8.md) for the separate-server setup, development commands and testing. The research phases follow below.

# FirstFail · Phase 1

**How early can a developer learn that a test failed, if the full suite still runs?**

When a developer pushes a change, continuous integration (CI) can run a batch of automated tests. We call one such batch a cycle. Each test checks a behaviour and reports a pass or a failure. Continuous delivery (CD) prepares tested changes for release. FirstFail studies the order of tests in CI. It does not deploy code or skip tests.

## Your first 10 minutes

1. Open [the interactive replay](reports/FirstFail_Replay.html) in Chrome or Edge. The analysis is included, so you can explore it offline with no installation.
2. Look at cycle 33. In file order, the first failure finishes in position 29. With previous failures first, test 115189 fails in position 1. Switch between the orders in the table to see its previous result.
3. Select cycle 41. Which rule finds a failure first now? Open cycle 1 to see why all-pass cycles have no first-failure time.
4. Open [Start_Here.ipynb](Start_Here.ipynb) for a step-by-step Python lesson, or follow the instructions below to regenerate all reports from the included dataset.

## Run on Windows

Extract the ZIP first. In VS Code, open the FirstFail folder that contains phase1.py and open a PowerShell terminal there. Use Python 3.12 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe phase1.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Start-Process .\reports\FirstFail_Replay.html
```

If Windows recognises the Python launcher instead, use `py -m venv .venv` on the first line. No activation or changes to PowerShell policy are needed.

The notebook is optional. To run it in VS Code, install the Jupyter extension and run `.\.venv\Scripts\python.exe -m pip install ipykernel`. Choose the .venv kernel, then run the cells in order. To run the script on macOS or Linux, create the virtual environment with `python3 -m venv .venv` and use `.venv/bin/python` in place of the Windows executable.

## What the data means

The [ABB Paint Control CSV](data/paintcontrol.csv) has 25,594 executions of 89 tests across 352 cycles. Of those executions, 4,956 failed (19.36%). The raw file is unchanged.

| Field | Meaning | How we use it |
| --- | --- | --- |
| Cycle | Number of the CI batch | Keep batches in chronological order |
| Id | Unique execution record | Reproduce the supplied row order |
| Name | A numeric identifier for a recurring test | Link that test across cycles |
| Duration | Approximate cost of this execution | Score the replay after deciding the order |
| Verdict | 1 means failed and 0 means passed | Check the result after ordering |
| LastRun | Timestamp supplied in the original data | Omitted from the first comparison |
| LastResults | History of outcomes supplied in the file | Rebuild history from earlier cycles to avoid same-cycle leakage |

**Why remove repeats?** There are 3,334 records beyond each test's first appearance within its cycle in the full CSV. The file does not distinguish every possible retry from an independent run. We retain the earliest row per (Cycle, Name) for a consistent set of tests to schedule. A failure that occurs only on a later attempt is outside this experiment.

## Read the Python in this order

- **load_runs** reads semicolon-separated values, checks the required columns, and checks for positive costs, unique execution IDs and valid verdicts.
- **inspect_data** counts rows, distinct tests and cycles. The average of zeroes and ones is the fraction of failures.
- **prepare** keeps cycles 1–281 and the first execution per test in each. Grouping on Name and shifting each column by one row gives the last earlier observation of that test. Missing history marks a new test.
- **choose_order** sorts the same test list three ways. File order is a reference drawn from the dataset. Shortest first uses previous duration. Previous failures first groups tests by earlier verdict, then sorts each group by estimated duration. Both history-based rules put new tests last and break remaining ties by Name.
- **score** adds up durations until the first failure finishes. Dividing by the full retained cycle cost makes cycles of different sizes comparable. For example, a 2-unit failure after a 4-unit pass in a 12-unit suite gives (4 + 2) / 12 = 50%.
- **compare** collects one result per cycle and ordering rule. It leaves the first-failure time blank when all tests pass. Giving these cycles a zero would make the rules look artificially fast.

## First results

The three rules replay the same 17,357 retained test executions across 281 development cycles. Among those, 194 cycles contain a failure and 87 pass entirely. Each failing cycle counts equally.

| Rule | Median share of runtime to first failure | Mean share | Cycles with a failure on test 1 |
| --- | ---: | ---: | ---: |
| File order | 10.90% | 23.47% | 36 / 194 |
| Shortest first | 4.30% | 24.02% | 26 / 194 |
| Previous failures first | 2.18% | 8.60% | 106 / 194 |

Previous failures first beat file order on 165 cycles, tied on 7 and lost on 22. Shortest first has a lower median than file order but a higher mean. It sometimes delays a long failing test until the end. Inspect cycle 14 for an example.

These are simulated results from simple rules. There is no trained ML model in Phase 1. The replay assumes one test runs at a time, outcomes stay fixed under reordering, the same set is available at cycle start, and gaps between tests cost nothing. File order is a proxy. The time estimates are shares of summed test durations, not actual elapsed time in a deployed pipeline. All retained tests finish, so total simulated work stays fixed.

## What comes next

In Phase 2, compute the last five retained outcomes per test, the percentage that failed, and the number of cycles since each test last failed. Use only cycles strictly earlier than the one being scored. A good first ML experiment is logistic regression. It must beat a strong simple rule to justify the extra complexity.

Use earlier development cycles to train and later development cycles to validate. Reserve cycles 282–352 for the final evaluation after choosing a model. The raw row counts above describe the entire file. No ranking comparison in this project uses those last 71 cycles.

## Files and sources

- [Cycle-level results](reports/by_cycle.csv) and [aggregate results](reports/summary.csv) are generated by phase1.py.
- make_report.py and replay_template.html generate the standalone offline report.
- tests/test_phase1.py uses Python's built-in unittest framework. It includes an explicit check against using a current outcome to choose the order.
- [Dataset provenance and licence](data/SOURCE.md) includes a source link, the exact SHA-256 and the original licence. The bundled copy means no dataset download is required.
