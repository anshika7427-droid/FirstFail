# Local dashboard

Run commands from the repository root.

On this Windows installation, double-click **Start-FirstFail.cmd** and open [FirstFail](http://127.0.0.1:5173). If it is already running, just open the link. [API documentation](http://127.0.0.1:8000/docs) and [health](http://127.0.0.1:5173/api/health) are available locally. Keep both ports private. Sign up with a unique username and a password of at least 12 characters. Each local account has a private workspace. Sessions expire after 24 hours. Log out from the sidebar on shared computers.

## Import a project

Sign in and select **Upload ZIP** or **Connect GitHub**. Try [the multi-language ZIP](../examples/multi-language-example.zip) or [the small Python ZIP](../examples/example-project.zip). Choose a unique lowercase name, select a scheduling goal and click **Import and run**. FirstFail detects the tests, calculates the queue, runs it and records one cycle. **Run again** reuses the ZIP or retrieves the current default branch. The latest imported run shows failure output.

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

The current Windows installation uses the Ubuntu WSL distribution with Bubblewrap and a systemd user manager. On a fresh installation, install requirements.txt into the application environment, run `.venv\Scripts\python.exe -m tools.install_wasi` and use `wsl.exe -d Ubuntu --exec python3 -I deploy/install_runner.py` from the project directory. Toolchain downloads are verified against registry digests. Run the installer under the account that will launch the service. For a Linux deployment, see [deployment and recovery](../deploy/README.md). Earlier phase notes describe previous versions.

## Run a built-in suite

1. Select **New project**, give it a unique lowercase name and choose **New cycle**.
2. Select one built-in suite or **All FirstFail tests**, then select **Load built-in tests**. This replaces the test names in the form. Remove individual lines if you want a subset.
3. Choose a goal and select **Generate queue**. Optionally add a second queue for comparison.
4. Select **Run tests**. The selected order runs once. The server records individual durations and outcomes, closes the cycle and calculates replays for all saved orders. Times exclude shared test fixtures and round up to at least one millisecond.

Only trusted repository tests in research/tests and tests/test_phase7.py through tests/test_phase8.py are available. Keep the repository private and review changes to these files before running them. The subprocess runs with your Windows account permissions. One execution or discovery can run at a time, with a 100-second timeout. A failed setup or timeout leaves the cycle open.

## Older projects

Projects created before accounts were added stay unassigned until you link them locally. After signing up, replace USERNAME with your lowercase username in this PowerShell command for the existing demo.

```powershell
.\.venv\Scripts\python.exe -m tools.launch assign demo-97603dde43 USERNAME
```

Refresh the dashboard. The command refuses to transfer projects that already have owners. You can also create a fresh example using **Load sample**.

## Local installation

The launcher uses the existing .venv and built frontend. It starts a separate PostgreSQL 19 cluster on 127.0.0.1 port 55432, creates database firstfail and uses the ff_app role. Keep firstfail_api/.local private and intact. It holds database files and generated credentials. FIRSTFAIL_DATABASE_URL overrides this selection. Ctrl+C in the launcher stops the web servers. To also stop the dedicated database run ` .venv\Scripts\python.exe -m tools.launch stop` from this directory.

Select a chart bar to inspect a recent completed cycle. For external suites, create a project, plan a cycle and run your tests externally. In Record results, enter outcomes or select a JSON file containing one result per test. For example, a one-test queue accepts `[{"name":"login","duration_ms":25,"verdict":0}]`. Use 0 for pass and 1 for fail. Check all values before saving permanently.

See [dashboard instructions](PHASE8.md) for the separate-server setup, development commands and testing. See [the research guide](../research/README.md) for earlier phases.
