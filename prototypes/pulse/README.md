# Pulse | Local AI dashboard with GitHub counters

Pulse monitors local Ollama inference, a Windows PC and an NVIDIA GPU. The dashboard stays on the reporting PC. A background worker can publish two cumulative numbers to the [GitHub profile](https://github.com/hari3642).

| Public metric | What adds to it |
| --- | --- |
| Local jobs completed | One successful **Run on Qwen** task or one successful `pulse_job.generate()` call. |
| Estimated cloud tokens saved | Ollama's input and output token counts for those local replacement tasks. |

Use these entry points for work that would otherwise go to the cloud. A cloud model may tokenize and respond differently, so this estimate cannot establish charges or quota changes. Benchmarks, failed or interrupted jobs, direct Ollama requests and unrelated apps are excluded.

## Start automatically on Windows

**Already using Pulse?** Save results, finish or cancel pending jobs and stop the earlier server. Use **Stop Pulse** at the bottom of the dashboard or Ctrl+C in the original server console. From this folder in your checkout, run these commands in PowerShell.

```powershell
git pull --ff-only
if ($LASTEXITCODE -eq 0) { .\EnableAutoStart.cmd }
```

Set a private passphrase twice on first setup (12–256 characters). Keep it in your password manager. Earlier temporary passphrases were never stored. Pulse saves a random salt and a PBKDF2-SHA256 verifier in `%LOCALAPPDATA%\PulsePrivate\dashboard.v1`. It leaves GitHub credentials with GitHub CLI. Neither shortcut contains a password or login token.

**EnableAutoStart.cmd** opens the locked dashboard now and adds two shortcuts for the current Windows account. Keep the checkout and Python 3.12 in place. When moving the project, stop Pulse and run the installer from the new location. The current user's [Windows Startup folder](https://support.microsoft.com/en-us/windows/configure-startup-applications-in-windows-115a420a-0bff-4a6f-90e0-1934c844e473) runs **Pulse Local AI** after sign-in. This requires a signed-in user and runs without an open terminal. The desktop shortcut **Open Pulse** starts the server or reopens the existing one in the same Windows session. Use the shortcut after a restart because the local port can change.

| What you want | What to do |
| --- | --- |
| Check services | Unlock Pulse and look at the Ollama and GitHub status lines. **Reconnect** retries both services while respecting a disabled GitHub connection. |
| Keep working offline | Use the local queue. Enabled GitHub sync retries when the network returns. If sign-in expired, run **LinkGitHub.cmd**. |
| Stop the background server | Save results, finish or cancel pending jobs, then select **Stop Pulse**. This leaves Ollama available to other apps and keeps startup enabled. |
| Change your saved passphrase | Stop Pulse, run **ChangePassword.cmd**, then use **Open Pulse**. |
| Turn off sign-in startup | Run **DisableAutoStart.cmd**. This removes the startup shortcut. The desktop shortcut, passphrase verifier and counters remain. You can delete the desktop shortcut separately. |
| Diagnose a failed launch | Run **Start.cmd** from this folder to see errors. If Windows disabled the startup entry, check Settings → Apps → Startup. |

On startup Pulse begins GPU monitoring and the single-job queue, then checks the [local model list](https://docs.ollama.com/api/tags). It gives the Windows Ollama app ten seconds to start. If port 11434 is free, Pulse can launch `ollama serve` on loopback. It rechecks availability, holds waiting jobs while Qwen is unavailable and leaves model downloads to you. The first real job loads Qwen into memory. Startup does not submit a test prompt or change the public counters. If publishing is enabled, previous unsent totals can sync on startup.

Only one tab can hold an active login. Close the browser tab or select **Lock** to leave the server running. Dashboard access expires after 15 minutes. Closing or restarting the server clears pending prompts and recent answers. Keep your Windows account locked when away.

## First-time setup for a reporting PC

Requirements are Windows x64, Python 3.12 with the py launcher, Ollama with `qwen2.5:3b` and an internet connection for GitHub. Running jobs requires a valid GPU temperature from `nvidia-smi` on NVIDIA GPU 0. No additional Python packages are required.

1. Stop earlier Pulse instances. Open Ollama and make sure `ollama list` includes `qwen2.5:3b`.
2. [Download the repository ZIP](https://github.com/hari3642/hari3642/archive/refs/heads/main.zip), extract it and open `hari3642-main\prototypes\pulse`. For an existing Git checkout, run `git pull --ff-only` and open `prototypes\pulse`.
3. Run **Connect.cmd** once. It launches the private server in one window and sets up GitHub in the other. The GitHub window installs GitHub CLI via WinGet if missing and starts browser sign-in if needed. Sign in as `hari3642` on the reporting PC. Never put a token in the project or a chat. To start the server alone use **Start.cmd**. If the server is already running use **LinkGitHub.cmd** to connect or retry without opening a second server.
4. Unlock the dashboard using your saved Pulse passphrase. If you have not enabled startup, set a temporary passphrase in the **Pulse local server** window and leave that window open. You may close the GitHub window when setup finishes. The **GitHub** indicator shows whether the totals are current, queued or awaiting retry.
5. Run a real replacement task under **Run on Qwen**. Check the local count and the profile. **Run test** deliberately leaves both counters unchanged.

Use **EnableAutoStart.cmd** for automatic sign-in startup or **Start.cmd** for manual startup. Both use the same publishing setting for this Windows user. **Disconnect.cmd** pauses future automatic writes. It leaves local counts and previously published totals intact. An already submitted write can still finish. Reconnecting catches up all accumulated counts, including jobs run while paused. **Publish.cmd** remains available for one manual update.

### If the dashboard says GitHub CLI unavailable

The private queue and counters keep working while publishing is pending. Pulse checks standard Windows GitHub CLI installation folders and the process search path on each retry. A restart with **Open Pulse** or **Start.cmd** can pick up a CLI installed during the previous setup.

1. If upgrading, save any results, finish or cancel waiting jobs and stop the server with **Stop Pulse** or Ctrl+C. Run `git pull --ff-only` from your checkout and open Pulse again.
2. If the warning persists, leave that one server open. Run **LinkGitHub.cmd** from the same Pulse folder in a second window. It checks installation and sign-in without starting a second dashboard.
3. Look for **Up to date** under **GitHub** and compare the public count to **All tracked jobs on this PC**. A retry can take up to the interval shown on the dashboard. Pulse acknowledges matching totals without creating another commit. You do not need to rerun completed tasks.

## Use the private dashboard queue

The dashboard starts even if GitHub sign-in fails. Choose an output limit of 128, 256 or 512 tokens. Submit one prompt at a time with **Run on Qwen** or **Add to queue**. A shorter limit can reduce work for brief answers and may truncate a longer reply. One dashboard job runs at a time with space for eight waiting jobs. The GPU benchmark shares that slot. **Pause queue** lets an active task finish and holds the others. **Cancel** removes a waiting job without counting it. **Resume queue** starts the next job. Pausing does not stop the GitHub worker.

The dashboard lists job numbers and states. Use **View** to retrieve a result. Pulse keeps up to ten recent results in process memory for 15 minutes. **Clear results** removes completed entries. Locking the dashboard leaves the queue running. Closing the server discards pending work and results. The cumulative numbers survive. Prompts and answers stay out of GitHub and the CSV.

## Automatic GPU cooldown

For a single GPU on a laptop, keep one Pulse server and set `OLLAMA_NUM_PARALLEL=1`. [Ollama's parallel requests](https://docs.ollama.com/faq) need more memory. Monitoring and GitHub publishing run alongside inference. Check the temperature status in **Local job queue**.

Pulse checks GPU 0 about once per second, waits for a new reading after each request and applies these fixed rules to dashboard jobs and generation tests.

| GPU reading | Behavior |
| --- | --- |
| 80°C or higher | Hold new starts. A running task can continue below 85°C. |
| 85°C or higher, or a missing, invalid or stale reading | Hold new starts and try to interrupt the current request by disconnecting from Ollama. A reading older than five seconds is stale. |
| At or below 70°C for 30 continuous seconds after a hold | Release the hold. A warmer sample resets the timer. An existing manual pause stays in effect. |

An **Interrupted** job contributes nothing to either total. Pulse discards its partial answer. Resubmit it manually after checking the cooling. Waiting jobs keep their order. The **Display alert** field controls the visual warning only.

These settings control when Pulse sends requests. They cannot guarantee a maximum temperature or stop other programs, and Ollama may take time to stop after disconnection. Pulse does not change hardware settings or fan speeds. If interruptions repeat, pause the queue and check the laptop's cooling before running more jobs.

## Connect a Python automation

Use the same Windows account. In the Pulse directory, or with it on the project's Python import path, replace the direct Ollama call for a local job with the following.

```python
from pulse_job import generate

result = generate("Summarize this project note in one sentence: The daily data import completed.")
print(result["response"])
```

The helper assembles the local Qwen stream into one dictionary and records a completed job once. Use `generate(prompt, limit=128)` for short replies. The temperature guard runs in the caller's process. `thermal.ThermalHold` means the request has yet to start. `thermal.ThermalStop` means the request was interrupted. Handle both in your script. Other processes share the counters but have independent queues and manual controls. Avoid overlapping scripts with dashboard jobs. Raw Ollama calls bypass Pulse. The background worker picks up these totals within a few seconds. For a server without the dashboard, run `py -3.12 publish.py --watch` after connecting, instead of running Start.cmd. Use a single worker on one reporting PC. Jobs recorded when the worker is stopped sync the next time it runs.

## Reliability and privacy

- Each job increments two SQLite totals in one transaction before any GitHub work. The local database at `%LOCALAPPDATA%\PulsePrivate\total.sqlite3` also stores the connection preference and last confirmed counts. Older totals are preserved. Session statistics reset on launch.
- Dashboard jobs wake the publisher immediately. The worker also checks the local database every three seconds for script jobs. When caught up, it checks access on startup and on request, with retries after failures. It does not poll GitHub continuously. It submits the latest cumulative snapshot, so close-together jobs or a backlog can share a commit. GitHub may cache the profile.
- Updates change only the two marked numbers in the profile README. The publisher verifies the account, checks for decreasing counts and uses the current file SHA to protect concurrent edits. It retries failed writes with increasing waits of one to fifteen minutes. A lost confirmation does not double count. Run LinkGitHub.cmd if sign-in has expired.
- GitHub exposes the commit author, time and differences between successive totals. People can sometimes infer how many tokens a single job used. Pulse does not upload prompts, results, logs, credentials, device metrics or the database. Keep CSV exports private and outside the repository.
- The dashboard binds to the loopback interface. No public port, inbound webhook or GitHub access to the server is required. See [operating notes](README.txt) for power calibration and limitations.

## Tests

Run `py -3.12 -m unittest discover -v` from this folder. Tests use temporary storage, simulated GPU readings, simulated GitHub calls and a local HTTP fixture. On Windows they also exercise the windowless server and create test shortcuts in temporary directories. They leave the real Startup folder, desktop and counters alone.
