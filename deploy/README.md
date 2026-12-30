# Deploying FirstFail with a separate execution host

The Windows launcher remains local. The hosted application expects a Linux web server with PostgreSQL and Nginx plus a separate x86-64 or ARM64 Linux execution host running Bubblewrap 0.11+, cgroup v2 and a systemd user manager. It refuses local execution when FIRSTFAIL_ORIGIN is set. Run the app as a dedicated unprivileged account without sudo or container socket access. Use a clean VM with no unrelated data in /usr. Keep ports 8000, 5173 and PostgreSQL private. Expose only the HTTPS proxy and the HTTP redirect. Use a controlled pilot before onboarding users.

## Runner network and identity

For Oracle Cloud Always Free use separate network security groups and remove broad default subnet SSH ingress. Only the web host receives public HTTP and HTTPS. Give the runner a private address and allow incoming TCP 22 only from the web security group. Do not give the runner an instance role or database access. Block runner access to instance metadata. Keep the database reachable only from the web host. Restrict runner egress to the required package registries through your network policy. The application relay accepts registry.npmjs.org, pypi.org and files.pythonhosted.org. For a zero-cost deployment, use only Always Free capacity in the home region. Use two VM.Standard.A1.Flex instances with one OCPU, 6 GB RAM and a 50 GB boot disk each. Keep the account on the free tier. Check existing tenancy usage and the zero-cost estimate before provisioning. Stop if Always Free capacity is unavailable. Avoid paid NAT, load balancers, managed database services and domain registration. Review the [Oracle allowance](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) before launching.

On the runner create an unprivileged ffrunner user with a systemd user session. Install coreutils, Bubblewrap and Python 3.14. Copy firstfail_api/linux_worker.py and firstfail_api/inside.py into /opt/firstfail as root-owned read-only files. Run deploy/install_runner.py under ffrunner. Verify user scopes support memory limits. Allow no web credentials, home directory mounts, privileged group membership or unrestricted login on this host.

On the web host create a dedicated Ed25519 key in ~/.config/firstfail/runner_key. Copy only the public key into ffrunner's authorized_keys, with the following restrictions on the same line. Replace WEB_PRIVATE_IP and the key placeholder.

```text
restrict,from="WEB_PRIVATE_IP",command="/usr/bin/timeout -k 5 200 /usr/bin/python3 -I /opt/firstfail/linux_worker.py" ssh-ed25519 PUBLIC_KEY
```

Set FIRSTFAIL_RUNNER_HOST in service.env to the runner's private hostname or IP. Obtain its SSH host public key using the trusted instance console. Put a verified known_hosts entry for that exact hostname in ~/.config/firstfail/runner_hosts. Never trust an unauthenticated key scan. Use mode 600 for the private key, known-hosts file and environment file. FirstFail forwards project files and test order over SSH. The worker uses a fresh namespace for each job. Dependency-based and hosted runs report one result per test file. Hosted execution does not fall back to local code when the SSH session fails.

## Provision the web application

1. Set DNS and issue a certificate for the hostname. Create a dedicated PostgreSQL database and non-superuser login with schema creation rights only in that database. Use authenticated TLS for a remote DB. Back up the database before the first start.
2. As the service account, put a clean checkout in ~/firstfail. Exclude .venv, node_modules and firstfail_api/.local from copies. Install Python 3.11 with venv support, Node 22, npm, coreutils, Bubblewrap and the Ubuntu system Python. Run these commands from the project root.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-phase7.txt
.venv/bin/python install_wasi.py
(cd frontend && npm ci && npm run build)
.venv/bin/python -m unittest discover -s tests
install -d -m 700 ~/.config/firstfail ~/.config/systemd/user
install -m 600 deploy/firstfail.service ~/.config/systemd/user/
```

3. In ~/.config/firstfail/service.env (mode 600), provide FIRSTFAIL_ORIGIN=https://your-domain, FIRSTFAIL_DATABASE_URL=postgresql+psycopg://user:password@host/database and FIRSTFAIL_TOKEN_KEY. Generate the latter once with `.venv/bin/python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`. Store its backup separately from the database. Keep the same key on restarts. URL-encode database credentials. Never commit these values.
4. Have the administrator enable lingering for the service user with loginctl enable-linger. From the user's login session run `systemctl --user daemon-reload` and `systemctl --user enable --now firstfail`. Check `journalctl --user -u firstfail`. Application startup creates missing tables. Do not launch multiple instances against the same database, as each runs a scheduler.
5. Substitute the domain and certificate paths in nginx.conf, install in Nginx's http context, validate with nginx -t and reload Nginx. Check that /api/health returns postgresql, anonymous /api/projects returns 401 and /api/runner/tests returns 403. Verify signup and logout, upload multi-language-example.zip, check the three results, then verify a private repository using a scoped test token, commit and disconnect.

## Operations and limits

- Schedule daily encrypted pg_dump -Fc backups and test pg_restore into a separate database. Monitor /api/health, Nginx errors, disk, service restarts, timeout rates and GitHub poll failures. Provision storage quotas. Keep registry, interpreter, browser and OS packages updated.
- To roll back, stop the service, restore the previous release with its dependencies and frontend build, then restart. Restore the previous database backup into a new database if needed and point the service at it. Retain the matching token encryption key.
- Hosted accounts support 10 projects. There is no application cap on runs per hour or runs per project. Each signed push is recorded before dispatch. A per-project lease prevents concurrent push runs. New deliveries and a daily Vercel wake-up retry overdue work. Free provider capacity, webhook delivery, repository permissions and valid tests are still required. Disconnecting a source removes its queued deliveries and preserves test history. Save the single-use recovery code separately. Addresses used for login are not automatically trusted for recovery.
- This configuration uses Linux namespaces on a shared kernel. Before accepting untrusted public tenants, put runners in separate disposable VMs, add a durable job queue, byte-level storage accounting and abuse monitoring, and conduct a security review and load test. The templates alone do not provision a domain, TLS, monitoring or backups.



### Optional Google sign-in and recovery emails

Use a dedicated Firebase Spark project with no billing account. Enable Google, Email/Password and Email link in Authentication, add firstfail.vercel.app to Authorized domains and register a web app. Leave the Firebase action URL at its default. Recovery uses a built-in email sign-in link. Spark limits these messages to five per day across the project, including setup. Keep recovery codes available.

Set FIRSTFAIL_FIREBASE_PROJECT to the project ID and FIRSTFAIL_FIREBASE_WEB_KEY to the public web app API key in production. Redeploy. These values are returned to the browser. Never put an admin credential or service account key into those fields. With either value missing, both options remain disabled. Use an API key restricted to the Firebase APIs required for authentication, with support for both browser and server requests.

Google opens a separate workspace keyed by the verified Google subject. No account is linked based on a matching address. Password users enable email recovery under Account recovery by opening the emailed link and confirming their current password. Firebase verifies a one-use email link against the address re-entered by the user. The server checks the address against the pending request. FirstFail keeps the actual password hash in its own database. Recovery links expire after 30 minutes. The recovery code still works without Firebase.

After setup test Google sign-in and repeat login. Verify an address on a test password account, then request a reset while signed out. Confirm the old password and session no longer work and a used link cannot be used again. Check spam and Firebase Spark quotas if mail does not arrive.
