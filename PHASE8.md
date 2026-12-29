# FirstFail · Phase 8 | React dashboard

The dashboard uses your existing Phase 7 API and its database. It runs on your laptop. The ZIP contains the React and TypeScript source, the compiled app, a local Python launcher, and five additional tests. The earlier Python files and the frozen Phase 6 evaluation stay unchanged.

## 1. Open the dashboard on Windows

Extract the **contents** of this ZIP into D:\FirstFail. Put phase8.py and the frontend folder next to phase7.py. Merge the tests folder. Keep frontend/dist intact.

**Terminal 1** runs the API. If [health](http://127.0.0.1:8000/health) already shows ok, postgresql and recent5, leave that terminal running. Otherwise, use the following commands and enter your PostgreSQL password at the hidden prompt.

```powershell
Set-Location D:\FirstFail
.\.venv\Scripts\python.exe .\phase7.py serve --postgres
```

**Terminal 2** runs the dashboard. In VS Code, click the plus button in the terminal panel to open a new PowerShell terminal. The explicit Python path uses the same virtual environment without activating it again.

```powershell
Set-Location D:\FirstFail
.\.venv\Scripts\python.exe .\phase8.py
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). Keep both terminals open. Stop each with Ctrl+C when finished. Your saved projects remain in the Phase 7 database.

## 2. Verify the connection

Look for PostgreSQL and Connected at the bottom of the left sidebar. On a narrow screen, open the menu first. If you see SQLite, the API is using its local file. Restart Phase 7 with --postgres to access your PostgreSQL projects. The dashboard itself never asks for a database password.

Choose your demo project from the project menu. If there are no projects, select **Load sample** and **Create sample**. This action saves a new, separate sample project with six cycles in the connected database. The demo values are fictional. Data is never inserted automatically on page load.

Select cycle 6. Click the two goal buttons and compare the results.

| Goal | First test | First match | Runtime share |
| --- | --- | ---: | ---: |
| Any failure | checkout | 4 ms | 20% |
| Pass → fail | search | 3 ms | 15% |

Every test contributes to the same 20 ms total. The goals have different definitions of a match. Avoid treating the 3 ms and 4 ms numbers as a performance benchmark. This example checks that the entire application works.

- Click a test name to inspect its ranking details. The recent failure indicator is a count, not a time series.
- The timeline represents a serial replay. Green segments are passes and coral segments are failures. The dark line marks the end of the first matching test.
- **Export** downloads a JSON copy of the entire selected cycle, even if search is filtering the table. A completed export includes results, which must stay out of planning requests.
- Imported cycles without saved plans show recorded results. The app does not invent a historical schedule.

## 3. Plan a cycle

1. In the demo, select cycle 6 and click **New cycle**. Use cycle 7 if it is available.
2. Choose **Any failure** and click **Use cycle 6 tests**. You can also type one unique test name per line. Click **Generate queue**. The request contains only the cycle number, goal and test names.
3. Optionally click **Add queue** before entering results. This saves a second order for the same tests under the other goal.
4. Run the tests outside the dashboard. This phase schedules tests and records results. It does not execute a test runner.
5. Click **Record results** and enter one pass or fail plus a positive whole duration in milliseconds per test. Check the values before saving. The API treats completed history as permanent. With two queues the same batch scores both.
6. For an abandoned plan use **Cancel cycle**. Cancellation keeps the cycle number reserved and contributes no outcomes. Finish or cancel the current cycle before opening a later one.

For a fresh project use **New project**, then **New cycle**. The first queue uses test name order because there is no history yet. After you record results, the next queue can use recent failures and durations. Each project stores its own history.

## 4. Understand the implementation

The browser calls /api on the dashboard port. The Python launcher forwards only the supported local API routes to Phase 7 on port 8000. PostgreSQL credentials remain with the backend. The original prioritize.py code calculates the five-run ordering. The three trained classifiers are still evaluation benchmarks.

| File | Role |
| --- | --- |
| phase8.py | Serves the compiled dashboard and forwards requests to the local API |
| frontend/src/api.ts | Typed requests, pagination and the optional example project |
| frontend/src/main.tsx | Project selection, cycle history, status and refresh |
| frontend/src/forms.tsx | Planning, adding a second queue, results and confirmation |
| frontend/src/overview.tsx | Replay, test outcomes, filtering, ranking details and export |
| frontend/src/style.css | Responsive layout and locally packaged fonts |
| tests/test_phase8.py | Asset serving, database-backed lifecycle and error handling |

The refresh button retrieves changes made in Swagger or another tab. The browser remembers the selected project in the current tab. A reload opens its latest cycle.

## 5. Test or edit

Run the full suite in a third PowerShell terminal or after stopping the two services. The default database tests use temporary SQLite files. The additional gateway test calls an isolated real Phase 7 API.

```powershell
Set-Location D:\FirstFail
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Expect 80 tests with Phases 1–8 present. Run only the five additional tests with the following command.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_phase8.py -v
```

Only developers changing the React source need Node.js and npm. The packaged build was made with Node 24. After editing the source, rebuild and reload the dashboard.

```powershell
Set-Location D:\FirstFail\frontend
npm ci
npm run build
```

## Troubleshooting

- **Missing file** — Use `Get-ChildItem D:\FirstFail -Recurse -Filter phase8.py` to check for a nested ZIP folder. The launcher and frontend folder must be in the project root.
- **Missing package** — Use `.\.venv\Scripts\python.exe -m pip install -r requirements-phase7.txt` from the project root.
- **Connection interrupted** — Check [API health](http://127.0.0.1:8000/health) and the Phase 7 terminal. Restore the server, click Retry and check saved history before resubmitting.
- **Port conflict** — For an API on 8001 and dashboard on 5174, run `.\.venv\Scripts\python.exe .\phase8.py --api-port 8001 --port 5174` and visit [http://127.0.0.1:5174](http://127.0.0.1:5174).
- **Open the URL** — Opening frontend/dist/index.html directly from File Explorer will not connect to the API.

This build is for local development. It binds to 127.0.0.1 and has no account authentication. Keep the servers private. The sample project uses multiple API requests, so a loss of connection during sample creation may leave a partial sample. A retry creates a new sample project.
