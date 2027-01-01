# Pulse | Private Windows AI dashboard

Pulse monitors an NVIDIA GPU, Windows resources and local Ollama inference. The dashboard is local. Publishing the estimated number of cloud tokens avoided is optional.

## Run locally

Use Windows x64, Python 3.12 with the py launcher, NVIDIA drivers and Ollama with qwen2.5:3b. No Python packages required.

```powershell
git clone --depth 1 https://github.com/hari3642/hari3642.git
Set-Location hari3642\prototypes\pulse
py -3.12 test_pulse.py
py -3.12 monitor.py
```

Choose a passphrase in the console. Unlock the browser and use **Run on Qwen** for a task you would have sent to a cloud service. The local server binds to loopback only. See [operating notes](README.txt) for sensor coverage and calibration.

## What the number means

Each successful replacement job adds Ollama's prompt_eval_count and eval_count once. This is a proxy for cloud usage avoided. Different tokenizers, caching and response lengths affect the comparison. It cannot establish billing savings or account quota changes. Benchmarks, historical usage and other apps are excluded.

The session resets at launch. Only a running integer persists across launches in a SQLite database under the Windows user's local app data folder (PulsePrivate/total.sqlite3). Keep the same Windows account and PC. Multiple machines are not combined.

## Publish an aggregate

The publisher is scoped to the owner of this repository. Install [GitHub CLI](https://cli.github.com/) and run `gh auth login` on the reporting PC once. Run `Publish.cmd`, check the number and enter YES to publish. This updates only the marked integer in the public profile README. It refuses to decrease the total or overwrite concurrent edits. No access token belongs in the source code.

Publication is manual. GitHub records the commit time, author and prior totals in public history. Prompts, responses, hardware data, passwords, exported files and the local database stay off GitHub. Keep private exports outside the project folder.
