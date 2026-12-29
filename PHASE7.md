# FirstFail · Phase 7 | FastAPI and PostgreSQL

FirstFail can now store a project’s test history, generate a queue before a cycle runs, then record results and replay the wait for the first matching failure. Each project has separate history. The API calls the same five-run planner you tested in Phase 6.

## 1. Install from PowerShell

Extract the contents of the Phase 7 ZIP into your existing FirstFail folder. Place phase7.py, requirements-phase7.txt and the firstfail_api folder beside prioritize.py. Merge the tests folder. Keep the phase5_example folder from Phase 5. No earlier files are replaced.

Run these commands with your virtual environment active.

```powershell
Set-Location D:\FirstFail
Get-Item .\phase7.py, .\prioritize.py, .\firstfail_api\main.py
python -m pip install -r .\requirements-phase7.txt
python -m unittest discover -s tests -v
```

Expect 75 tests across all seven phases. The default tests use temporary SQLite files. If you extracted all previous phases into a new folder, run `python phase2.py` once before the full tests to create the Phase 2 feature table. To check just the 16 backend tests, run `python -m unittest discover -s tests -p test_phase7.py -v`.

## 2. Choose a database

### PostgreSQL on Windows

Use this path if a local PostgreSQL server is installed and running. The commands assume 127.0.0.1, port 5432 and the PostgreSQL user postgres. If your server uses other settings, append `--pg-user your_role --pg-port 5433` with your values to each command.

```powershell
python .\phase7.py init-postgres
python .\phase7.py demo --postgres
python .\phase7.py serve --postgres
```

The first command connects to the postgres maintenance database. It creates a database named firstfail only if missing. The role needs permission to create that database, or you can have it created separately and skip the first command. Use a dedicated development database. Starting the app creates the three FirstFail tables there if missing.

Each command asks for the PostgreSQL role's password. Enter it in the terminal. Characters stay hidden as you type. The script does not save that password. Use a local development role with access only to the intended database for regular use.

### SQLite for a quick demo

No database service is required. With FIRSTFAIL_DATABASE_URL unset, run these two commands.

```powershell
python .\phase7.py demo
python .\phase7.py serve
```

The first command runs the API inside the Python process. It creates a sample project, exercises the routes, prints the results and exits. The second starts the actual HTTP server. SQLite data persists in firstfail_api/.local/firstfail.db. The two databases have separate data. Use the same database choice for both commands.

For automation, the app also accepts a PostgreSQL connection URL in the FIRSTFAIL_DATABASE_URL environment variable. Supply it through a secret manager and omit --postgres. The CLI refuses ambiguous settings. It never silently switches to SQLite after a PostgreSQL connection failure.

## 3. Check the demo

Each demo makes one new project with a name such as demo-abc1234567 and loads the five sample cycles from Phase 5. It saves both plans for cycle 6 before submitting the example outcomes. These are invented runs for learning. They are separate from the ABB final evaluation.

| Goal | First two tests | First matching failure | Share of this 20 ms example |
| --- | --- | --- | ---: |
| any | checkout, login | checkout at 4 ms | 20% |
| change | search, profile | search at 3 ms | 15% |

The demo prints a stored cycle path. Once the server is running, open [the API documentation](http://127.0.0.1:8000/docs) and [the database health check](http://127.0.0.1:8000/health). Keep the server terminal open. Stop it with Ctrl+C. To change the port, append `--port 8001` to the serve command and use that port for all URLs.

In the documentation, open **GET /projects**, choose **Try it out** and **Execute**. Copy your demo slug. Then open **GET /projects/{slug}/cycles/{cycle}** and enter that slug and cycle 6. The response contains the planned queues, submitted results and replay metrics.

## 4. Try your own next cycle

The following example uses PowerShell in a second terminal while the server is running. Replace the sample slug with the exact project slug printed by your demo. The commands create a new cycle 7 in that demo project.

```powershell
$base = 'http://127.0.0.1:8000'
$slug = 'demo-abc1234567'
$plan = @{
    cycle = 7
    mode = 'any'
    tests = @('checkout', 'search', 'login')
} | ConvertTo-Json
$queue = Invoke-RestMethod -Method Post -Uri "$base/projects/$slug/plans" -ContentType 'application/json' -Body $plan
$queue.queue | Format-Table
```

The planner accepts just the cycle number, mode and names. It computes the latest known result, recent failure count and last duration from the project's stored history. You can request mode change for the same test list before completing the cycle.

Now submit simulated first-attempt results.

```powershell
$batch = @{
    results = @(
        @{ name = 'checkout'; duration_ms = 4; verdict = 0 }
        @{ name = 'search'; duration_ms = 3; verdict = 1 }
        @{ name = 'login'; duration_ms = 2; verdict = 0 }
    )
} | ConvertTo-Json -Depth 5
$cycle = Invoke-RestMethod -Method Put -Uri "$base/projects/$slug/cycles/7/results" -ContentType 'application/json' -Body $batch
$cycle.replay.any
```

A verdict of 0 means pass. A verdict of 1 means failure. Durations are positive whole milliseconds. The replay counts all tests through the first match. It returns null timing fields when no matching failure exists. The replay assumes serial execution and the durations you supply. It does not run tests or measure a live pipeline.

## 5. API reference

| Method and path | Purpose |
| --- | --- |
| GET /health | Check the database connection and planner name |
| POST /projects | Create a unique project with a lowercase slug such as shop |
| GET /projects | List projects using limit and offset |
| POST /projects/{slug}/plans | Store an any or change plan using completed history |
| PUT /projects/{slug}/cycles/{cycle}/results | Save a complete batch, or import an earlier completed cycle in chronological order |
| GET /projects/{slug}/cycles | List cycles newest first, with limit and offset |
| GET /projects/{slug}/cycles/{cycle} | Inspect saved queues, results and replay |
| POST /projects/{slug}/cycles/{cycle}/cancel | Close an abandoned plan without adding its results to history |

The three tables are ff_projects, ff_cycles and ff_results. The cycle record stores the original pre-run queues. A result is unique by project, cycle and test name. Data goes into one transaction per write request. Concurrent writers to the same project are serialized.

- A cycle can have two plans, one per mode, using the same set of 1–500 unique names. Unknown tests are placed last.
- Each project has at most one open cycle. Complete or cancel it before starting a later one. Gaps in cycle numbers are allowed. Cancelled numbers remain reserved.
- For an initial history import, submit completed batches oldest first without planning. A completed cycle cannot gain a new plan after its results are known.
- Repeating a matching request returns its saved plan or result. Conflicting changes to completed history are rejected.
- A 404 response means an unknown project or cycle. A 409 indicates a state conflict. A 422 indicates invalid input. Read the response detail before retrying.
- If the server starts but the interactive documentation is blank, the browser may be unable to load Swagger UI assets. The PowerShell calls and /openapi.json can still be used.

## 6. What to study

1. Start with firstfail_api/schemas.py. Notice the separate input types for planning and results.
2. Read firstfail_api/main.py to see how HTTP requests reach the service.
3. Open firstfail_api/service.py and follow build_queue. It reads earlier results, calls prioritize.make_inputs and prioritize.rank, then stores the plan. The trained classifiers remain benchmarks. The service uses the rule selected in Phase 5.
4. Read firstfail_api/database.py for the tables and transaction boundaries. Review tests/test_phase7.py for the retry, cancellation and concurrent request examples.

For an optional PostgreSQL test run, set FIRSTFAIL_TEST_DATABASE_URL to a disposable PostgreSQL database whose name ends in _test. The suite creates tables and uniquely named test projects there. It leaves those test projects in that database. Regular runs ignore the application database and use temporary SQLite files.

This is a local development API bound to 127.0.0.1. It has no user authentication. Do not expose it publicly or store sensitive test data here. Phase 6 remains unchanged. Use fresh data to evaluate future changes to the ranking algorithm.
