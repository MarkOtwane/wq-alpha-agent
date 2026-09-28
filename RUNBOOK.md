# RUNBOOK — running the alpha agent from scratch

Every command here is PowerShell, one per block. Run them from the `WQ-alphathon`
folder unless noted.

---

## Part A — one-time setup (skip if `.venv` already exists)

**A1. Create the virtual environment**

```powershell
python -m venv .venv
```

**A2. Activate it**

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks the script, allow it for this session only, then retry A2:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

**A3. Install the package**

```powershell
pip install -e .
```

**A4. Create `.env`**

Copy `.env.example` to `.env` and fill in the blanks in a text editor.
`.env` is gitignored. Never paste credentials into a chat or commit them.

```powershell
Copy-Item .env.example .env
```

Required values:

| Variable | What it is |
|---|---|
| `WQ_BRAIN_EMAIL` | your platform.worldquantbrain.com login |
| `WQ_BRAIN_PASSWORD` | that account's password |
| `WQ_LLM_PROVIDER` | `openai` for Google AI Studio, or `openrouter`, or `ollama` |
| `WQ_LLM_API_BASE` | `https://generativelanguage.googleapis.com/v1beta/openai` for Gemini |
| `WQ_LLM_MODEL` | `gemini-flash-latest` |
| `WQ_LLM_API_KEY` | your AI Studio key (not needed for `ollama`) |

---

## Part B — every session

**B1. Open PowerShell in the project folder and activate the venv**

```powershell
cd "C:\Users\User\Desktop\Claude Playground\Quant and Trading\WQ-alphathon"
```

```powershell
.\.venv\Scripts\Activate.ps1
```

The prompt should now start with `(.venv)`.

**B2. Check the AI provider is configured**

```powershell
wq-agent providers test
```

Expect: `Provider configuration looks usable.`

**B3. Check BRAIN authentication**

```powershell
wq-agent brain auth-check
```

Expect: `{'authenticated': True, 'mode': 'remote', 'user': {'id': '...'}}`

**B4. Decide mock or live**

Mock replays a canned result and spends zero BRAIN simulations. Use it when
testing the plumbing, never when hunting a real alpha — it returns the same fixed
payload no matter what expression you send.

Mock ON:

```powershell
$env:WQ_BRAIN_MOCK_RESULT_PATH = "tests\data\simulation_result.json"
```

Mock OFF (real simulations):

```powershell
$env:WQ_BRAIN_MOCK_RESULT_PATH = ""
```

---

## Part C — running the loop

**C1. Fresh idea from the AI, then refine to 8/8**

```powershell
wq-agent loop --candidate-count 3 --max-iterations 4 --family-limit 99
```

**C2. Refine an alpha you already have**

```powershell
wq-agent loop --seed-expression "signed_power(rank((open - close) / (high - low)) * rank(ts_rank(volume, 220)), 0.0027)" --max-iterations 0 --family-limit 99
```

**C3. Simulate one expression, no loop (cheapest way to test)**

```powershell
wq-agent brain simulate --expression "signed_power(rank((open - close) / close) * rank(ts_rank(volume, 120)), 0.3)"
```

### Flags

| Flag | Meaning |
|---|---|
| `--candidate-count N` | how many fresh ideas to generate and simulate in the seed round |
| `--max-iterations N` | refinement simulations. `0` = unlimited, run until 8/8 |
| `--family-limit N` | reject a candidate if more than N submitted alphas share its family. `99` disables it |
| `--max-refine-failures N` | consecutive rejected/failed refinements before giving up (default 5) |
| `--seed-expression "..."` | refine this alpha instead of generating one |

Simulation cost of a run: `candidate-count` + up to `max-iterations`, fewer if it
reaches 8/8 early. Zero in mock mode.

---

## Part D — after the loop

The loop **never submits**. When it reaches 8/8 it prints the command to run,
which requires typing the confirm phrase explicitly:

```powershell
wq-agent submit-ready --alpha-id <ALPHA_ID> --confirm SUBMIT
```

Submission is irreversible and spends a competition slot. Read the gate output
before running it.

After a real submission, update `submitted-alphas.md` and the `memory.md` running
log — the guard reads `submitted-alphas.md` to detect correlation hazards, so an
un-updated file makes the next run blind to it.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `The token '&&' is not a valid statement separator` | bash syntax in PowerShell | run one command per line |
| `Missing WQ_LLM_API_KEY` | `.env` missing or key blank | check Part A4 |
| `BRAIN rejected the credentials (401)` | wrong login, or biometric/persona check required | verify login on the website first |
| `Family '...' is already crowded` | family limit lower than the submitted count | raise `--family-limit` |
| `Expression is too close to a submitted alpha` | ≥0.92 token overlap | genuine duplicate — change the expression, not the flag |
| `unverified operators: X` | operator not in `wq-brain-operators.md` | swap for a verified one |
| Results identical every run, alpha id `MOCK0001` | mock mode still on | see B4, mock OFF |
| `Self-correlation unavailable` | gate 8 endpoint returned something unexpected | not yet verified against live BRAIN — capture the message |

---

## Where things are

| Path | What |
|---|---|
| `.env` | credentials (gitignored, never commit) |
| `logs/` | one JSON file per iteration, plus run summaries |
| `submitted-alphas.md` | correlation hazards — the guard reads this |
| `wq-brain-operators.md` | the only operators allowed |
| `memory.md` | winning patterns, family map, running log |
| `CLAUDE.md` | the 8 gates and the OS-score strategy |
