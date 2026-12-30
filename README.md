# FirstFail

[Open FirstFail](https://firstfail.vercel.app) to import a test project, run checks, and review failures. The planner uses earlier results to decide which tests should run first.

## Getting started

1. Sign in using the same method you used to create your workspace. Google, GitHub and password logins keep separate workspaces.
2. Connect a GitHub repository or upload the [Python example](examples/example-project.zip) or [multi-language example](examples/multi-language-example.zip).
3. Review the latest run and open failed checks to see their output.

Password users can verify an address under Account recovery or use their saved recovery code. Google and GitHub users recover access through their sign-in provider.

## Repository guide

| Folder | Responsibility |
| --- | --- |
| [frontend/src](frontend/src) | React entry point, authentication screens, workspace components and API clients |
| [api](api) | Vercel entry point and server dependencies |
| [firstfail_api](firstfail_api) | FastAPI routes, PostgreSQL, scheduling, GitHub and test execution |
| [tools](tools) | Local launcher, database commands, dashboard gateway and WASI installer |
| [tests](tests) | Application tests and discovery of the research suite |
| [examples](examples) | ZIP files for trying imports |
| [research](research) | Original experiments, datasets, reports, notebook and frozen evaluation |
| [docs](docs) | Local setup and historical API and dashboard guides |
| [deploy](deploy) | Hosting instructions and Linux configuration |

## Local development

From the repository root, install the local dependencies in a virtual environment. The committed dashboard in frontend/dist supports offline startup. Rebuild it after editing the frontend.

```powershell
python -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
python -m unittest discover -s tests
```

On Windows, follow the [local setup guide](docs/local.md) before starting Start-FirstFail.cmd. For the hosted app see [deployment and recovery](deploy/README.md). Keep credentials and local database files out of Git.

Run historical commands from the research directory. The original relative paths and frozen input hashes are preserved.
