# Pulse | Private Windows AI dashboard

Pulse monitors an NVIDIA GPU, Windows resources and local Ollama inference. The dashboard is local. You can share two cumulative numbers on GitHub while keeping the dashboard private.

## Run locally

Use Windows x64, Python 3.12 with the py launcher, NVIDIA drivers and Ollama with qwen2.5:3b. No Python packages required.

```powershell
git clone --depth 1 https://github.com/hari3642/hari3642.git
Set-Location hari3642\prototypes\pulse
py -3.12 test_pulse.py
py -3.12 monitor.py
```

Choose a passphrase in the console. Unlock the browser and use **Run on Qwen** for a task you would have sent to a cloud service. The local server binds to loopback only. See [operating notes](README.txt) for sensor coverage and calibration.

## What the counters measure

| Public metric | How Pulse counts it |
| --- | --- |
| Local jobs completed | One per successful **Run on Qwen** request. |
| Estimated cloud tokens saved | The sum of Ollama's `prompt_eval_count` and `eval_count` for those replacement tasks. |

Benchmarks, failed requests and activity in other apps are excluded. The token estimate uses local counts. A cloud model might tokenize or answer differently, so these numbers cannot establish billing savings or remaining quota.

Pulse saves both totals together in the Windows user's `%LOCALAPPDATA%\PulsePrivate\total.sqlite3` file. Session counters reset at launch. Use one PC and Windows account for both reporting and publishing.

### Upgrade from the token-only edition

Stop the old server, update the project files and restart Pulse. For a Git checkout, run `git pull --ff-only` from the repository first. Pulse preserves your existing token total and initializes completed jobs at zero. The old edition did not retain a lifetime job count.

## Publish both totals

The publisher is scoped to the owner of this repository. Install [GitHub CLI](https://cli.github.com/) and run `gh auth login` on the reporting PC once. Run `Publish.cmd`, check both numbers and enter YES to publish. This updates only the two marked numbers in the profile README in one commit. It refuses to decrease either total or overwrite concurrent edits. Keep credentials out of the project folder.

Publication is manual. GitHub records the commit time, author and prior totals in public history. Prompts, responses, hardware data, passwords, exported files and the local database stay off GitHub. Keep private exports outside the project folder.
