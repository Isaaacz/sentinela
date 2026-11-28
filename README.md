# Sentinela

[![Testes](https://github.com/Isaaacz/sentinela/actions/workflows/testes.yml/badge.svg)](https://github.com/Isaaacz/sentinela/actions/workflows/testes.yml)

A Linux system monitor that learns what "normal" looks like on your machine and warns you when memory starts behaving abnormally, such as a slow memory leak.

It reads CPU, RAM and swap straight from `/proc` every 10 seconds, stores the samples in SQLite, and scores each one with an **Isolation Forest** (unsupervised anomaly detection) trained on your own usage history. When the anomaly persists, it shows a desktop notification.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/vazamento-escuro.svg">
  <img src="docs/vazamento-claro.svg" alt="RAM climbing during a simulated leak; the detector flags the samples where the 5-minute rise count leaves the normal range and alerts at 20:14, about four minutes in" width="100%">
</picture>

<sub>The simulated leak from the experiment below, replayed through the current detector (redraw it with <code>docs/grafico_vazamento.py</code>).</sub>

```
16:01:24 | CPU 6.5% | RAM 83.6% | Swap 52.5%
16:01:35 | CPU 2.2% | RAM 80.6% | Swap 58.1%
...
20:16:24 | CPU 1.4% | RAM 84.8% | Swap 15.4% | anomalia 5/6   → 🔔 alert
```

<img src="docs/central.gif" alt="The Sentinela page on the desktop: RAM, swap, 5-minute rise count and average CPU, the memory chart over 30 minutes, 3 hours and 24 hours, then the model tab with the live score and each value against its normal range" width="100%">

<sub>On my desktop, <code>estado.json</code> feeds a page in the notch of my shell, <a href="https://github.com/Isaaacz/glasstty">glasstty</a>: the current readings, the memory chart, the live score and how each value sits against your normal range. The page is a personal glasstty extra, not part of this repository.</sub>

## How it works

```
/proc/meminfo, /proc/stat ──► coletor.py ──► SQLite (banco.py)
                                                  │
                         features.py  ◄───────────┘
                    (sliding windows in SQL)
                              │
                         modelo.py ── Isolation Forest, trained on normal usage
                              │
                        sentinela.py ── needs 5 of the last 6 checks to be anomalous
                              │
                         alertas.py ── notch (glasstty) → notify-send → terminal
```

| File | What it does |
|---|---|
| `coletor.py` | Parses `/proc/meminfo` (using `MemAvailable`, not `MemFree`) and `/proc/stat` (CPU usage = the difference between two readings, with idle + iowait counted as idle) |
| `banco.py` | SQLite schema and inserts with named placeholders |
| `features.py` | Builds features with SQL window functions (`LAG`, `SUM ... OVER`), discarding windows that cross gaps in collection |
| `modelo.py` | Trains and evaluates the Isolation Forest, keeping the simulated leak out of training and using it as the test set |
| `sentinela.py` | The main loop: collect → save → score → alert, with a persistence rule and a 5-minute cooldown |
| `alertas.py` | Desktop notification with graceful fallback |
| `vazador.py` | Leak simulator: allocates 20 MB every 10 s, up to 1 GB |

## The memory leak experiment

The detector was designed from real data, not guesswork. These are the steps that shaped it.

**1. The obvious feature fails.** My first idea was to look at how much RAM grew over 5 minutes. On real data, the largest growth (+26.5 points) came from simply opening a heavy application. I then ran `vazador.py` to simulate a leak:

| | Opening an app | Simulated leak |
|---|---|---|
| RAM growth in 5 min | **+26.5** in one jump | only **+3 to +9** |
| Duration of the rise | ~1 min, then flat | **8 minutes**, non-stop |
| CPU | spike to **65%** | flat at **1–2%** |

A rule like "alert on big growth" would fire on every app launch and **miss the leak**.

**2. Features that capture the leak's signature.** A leak is a small, *persistent* rise while nothing is using the CPU. Counting consecutive rises didn't work, because RAM jitters ±0.5 points between samples, so the longest streak during the leak was only 8. A noise-tolerant version did work:

- `saldo_30`: rises minus falls of RAM over the last 30 samples (~5 min)
- `cpu_media`: mean CPU over the same window

During the leak, `saldo_30` reached **+17** with CPU at 1.5%. Across the whole rest of the dataset it never went above +10, and the app launch scored about 0.

**3. Two modeling lessons.**
- **Training on everything hid the leak.** Its ~100 similar samples formed a dense cluster, and Isolation Forest only isolates *rare* points. The leak period is now excluded from training and used as the test set.
- **More features made it worse.** With all five features (CPU, RAM, swap, `saldo_30`, `cpu_media`), nothing was flagged, because the noisy instantaneous CPU took most of the random splits. Keeping only `uso_pct`, `saldo_30` and `cpu_media` worked best:

| Features | Leak samples flagged | First detection |
|---|---|---|
| all 5 | 0 | none |
| `saldo_30` + `cpu_media` | 6 | 20:12:55, then lost |
| **`uso_pct` + `saldo_30` + `cpu_media`** | **38** | **20:12:55**, about 3 min after the leak started |

False-alarm rate on normal usage: **~1%** of samples.

**4. From samples to alerts.** Running live, heavy browser use (RAM oscillating between 85% and 89%) made individual samples flicker between normal and anomalous. Requiring **5 of the last 6 checks** (~1 min) to be anomalous fixed it. Replaying the full history through both rules:

| Rule | Alerts | Leak detected | Heavy browser session |
|---|---|---|---|
| any anomalous sample | 5 | 20:14 | alert (false positive) |
| **5 of the last 6** | **2** | **20:16** | silent |

The trade-off: the leak is caught about 2 minutes later in exchange for far fewer false alarms.

**5. Saying why.** An alert that only lists numbers leaves you to work out which one is wrong. At training time the detector keeps each feature's normal range (the 1st to 99th percentile of your own usage), and the notification names what left it, the most extreme first:

```
Sentinela: memória subindo sem parar
subiu 15 vezes mais do que desceu em 5 min (seu normal vai até 6)
RAM em 92.4% (seu normal vai até 84.7%)
RAM 92.4% · swap 15.4% · saldo +15 em 5 min · CPU média 1.5%
```

Isolation Forest scores the *combination*, so every value can sit inside its own range and the point still be one your usage never produced; the alert then says exactly that ("combinação incomum"). The same ranges, the current score and the recent checks are written to `~/.cache/sentinela/estado.json` on every sample, for any interface that wants to show them.

**6. More history broke it.** A week later, replaying the experiment against the grown history, the detector flagged **none** of the 115 leak samples. Isolation Forest builds each tree from a subsample, 256 points by default, and draws its cuts inside that subsample's range; with thousands of ordinary samples, the leak's `saldo_30` of +17 stopped being isolated faster than everything else, and the result swung with the random seed. Letting every tree see the whole history (capped at 16,384 samples, which keeps the daily retrain at about 6 s for 30 days of data) made it stable again. Five seeds per row:

| Training samples | Default (256 per tree) | Whole history per tree |
|---|---|---|
| 1,800 | 16–39 flagged, alert by 20:14 | 39–46 flagged, alert by 20:14 |
| 3,000 | 21–32 flagged, alert by 20:16 | 33–39 flagged, alert at 20:13 |
| 4,500 | 0–22 flagged, sometimes **no alert** | 29–34 flagged, alert by 20:14 |
| 6,200 | 0–13 flagged, usually **no alert** | 26–34 flagged, alert by 20:14 |

False alarms stay at ~1% of samples either way. The lesson: an anomaly detector that retrains on its own data needs its evaluation replayed as that data grows, not just once.

## Running it

Requires Linux (it reads `/proc`) and Python 3.15.

```bash
git clone https://github.com/Isaaacz/sentinela.git
cd sentinela
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python sentinela.py
```

The detector needs at least 300 samples (~1 hour) before it starts scoring. Until then, it only collects, and tries to train again every 10 minutes, so detection switches on by itself once there is enough data. After that it retrains once a day (and on every start), so it keeps adapting to your usage; if a retrain fails, it keeps the detector it had. The database keeps the last 30 days (about 13 MB), pruned at start and with each daily retrain; the simulated leak is never pruned, since it is the experiment's test set.

### As a systemd user service

```bash
systemctl --user link "$PWD/sentinela.service"
systemctl --user enable --now sentinela.service
journalctl --user -u sentinela -f
```

The unit starts with the graphical session (so notifications have a desktop bus), uses the venv's Python, and stops with `SIGINT`, so the database is closed cleanly on the same path as Ctrl+C.

### Simulating a leak

With Sentinela running for at least 6 minutes:

```bash
python vazador.py
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest -v
```

The 23 tests never touch the real `/proc` or the real database: `/proc` files are faked with `mock_open`, features are tested against an in-memory SQLite database with synthetic samples, and the alert logic runs with a fake model. They run on every push in GitHub Actions.

## Limitations

- It detects RAM that is **rising** abnormally, not RAM that is high and stable. After the simulated leak stopped growing and just held 1 GB, the detector went back to "normal". The alert had already fired by then.
- The model retrains on recent history, so a very slow leak spread over days could gradually be learned as normal (concept drift).
- The detection numbers above come from a single simulated leak on one machine (7.4 GB RAM, 12 threads).
- Keeping scikit-learn loaded costs ~140 MB of RAM. On a small server, the model could be trained once, saved with `joblib`, and loaded by a lighter process.

## Stack

Python · SQLite (window functions) · scikit-learn (Isolation Forest) · NumPy · pytest · systemd · GitHub Actions · Linux `/proc`
