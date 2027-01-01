# Pulse | Local AI dashboard with GitHub counters

Pulse monitors local Ollama inference, a Windows PC and an NVIDIA GPU. The dashboard stays on the reporting PC. A background worker can publish two cumulative numbers to the [GitHub profile](https://github.com/hari3642).

| Public metric | What adds to it |
| --- | --- |
| Local jobs completed | One successful **Run on Qwen** task or one successful `pulse_job.generate()` call. |
| Estimated cloud tokens saved | Ollama's input and output token counts for those local replacement tasks. |

Use these entry points for work that would otherwise go to the cloud. A cloud model may tokenize and respond differently, so this estimate cannot establish charges or quota changes. Benchmarks, failed jobs, direct Ollama requests and unrelated apps are excluded.

## Connect the reporting PC

Requirements are Windows x64, Python 3.12 with the py launcher, Ollama with `qwen2.5:3b` and an internet connection for GitHub. NVIDIA drivers enable GPU readings. No additional Python packages are required.

1. Stop earlier Pulse instances. Open Ollama and make sure `ollama list` includes `qwen2.5:3b`.
2. [Download the repository ZIP](https://github.com/hari3642/hari3642/archive/refs/heads/main.zip), extract it and open `hari3642-main\prototypes\pulse`. For an existing Git checkout, run `git pull --ff-only` and open `prototypes\pulse`.
3. Run **Connect.cmd** once. It launches the private server in one window and sets up GitHub in the other. The GitHub window installs GitHub CLI via WinGet if missing and starts browser sign-in if needed. Sign in as `hari3642` on the reporting PC. Never put a token in the project or a chat. To start the server alone use **Start.cmd**. If the server is already running use **LinkGitHub.cmd** to connect or retry without opening a second server.
4. Set a private passphrase in the **Pulse local server** window and unlock the browser dashboard. Leave the server window open. You may close the GitHub window when setup finishes. The **GitHub** indicator shows whether the totals are current, queued or awaiting retry.
5. Run a real replacement task under **Run on Qwen**. Check the local count and the profile. **Run test** deliberately leaves both counters unchanged.

After a restart launch **Start.cmd**. It remembers the publishing setting for this Windows user. Locking or closing the browser leaves the console worker running. Ctrl+C stops the process. **Disconnect.cmd** pauses future automatic writes. It leaves local counts and previously published totals intact. An already submitted write can still finish. Reconnecting catches up all accumulated counts, including jobs run while paused. **Publish.cmd** remains available for one manual update.

## Use the private dashboard queue

The dashboard starts even if GitHub sign-in fails. Submit jobs with **Run on Qwen**. One dashboard job runs at a time with space for eight waiting jobs. The GPU benchmark shares that slot. **Pause queue** lets an active task finish and holds the others. **Cancel** removes a waiting job without counting it. **Resume queue** starts the next job. Pausing does not stop the GitHub worker.

The dashboard lists job numbers and states. Use **View** to retrieve a result. Pulse keeps up to ten recent results in process memory for 15 minutes. **Clear results** removes completed entries. Locking the dashboard leaves the queue running. Closing the server discards pending work and results. The cumulative numbers survive. Prompts and answers stay out of GitHub and the CSV.

The temperature alert is visual. Check cooling before leaving sustained workloads unattended. Starting another server will create a separate queue. Keep just one running.

## Connect a Python automation

Use the same Windows account. In the Pulse directory, or with it on the project's Python import path, replace the direct Ollama call for a local job with the following.

```python
from pulse_job import generate

result = generate("Summarize this project note in one sentence: The daily data import completed.")
print(result["response"])
```

This sends one non-streaming request to the local Qwen model and records it once. It returns the response as a dictionary. Calls from Python use Ollama directly and share the counters, bypassing the dashboard queue and its pause control. The console worker picks up these totals within a few seconds. For a server without the dashboard, run `py -3.12 publish.py --watch` after connecting, instead of running Start.cmd. Use a single worker on one reporting PC. Jobs recorded when the worker is stopped sync the next time it runs.

## Reliability and privacy

- Each job increments two SQLite totals in one transaction before any GitHub work. The local database at `%LOCALAPPDATA%\PulsePrivate\total.sqlite3` also stores the connection preference and last confirmed counts. Older totals are preserved. Session statistics reset on launch.
- Dashboard jobs wake the publisher immediately. The worker also checks the local database every three seconds for script jobs. It makes no GitHub requests while caught up. It submits the latest cumulative snapshot, so close-together jobs or a backlog can share a commit. GitHub may cache the profile.
- Updates change only the two marked numbers in the profile README. The publisher verifies the account, checks for decreasing counts and uses the current file SHA to protect concurrent edits. It retries failed writes with increasing waits of one to fifteen minutes. A lost confirmation does not double count. Run LinkGitHub.cmd if sign-in has expired.
- GitHub exposes the commit author, time and differences between successive totals. People can sometimes infer how many tokens a single job used. Pulse does not upload prompts, results, logs, credentials, device metrics or the database. Keep CSV exports private and outside the repository.
- The dashboard binds to the loopback interface. No public port, inbound webhook or GitHub access to the server is required. See [operating notes](README.txt) for power calibration and limitations.

## Tests

Run `py -3.12 -m unittest discover -v` from this folder. Tests use temporary storage, simulated GitHub calls and a local HTTP fixture. They do not publish artificial counts.
