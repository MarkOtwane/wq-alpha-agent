# WQ Alpha Agent

An automated research loop for the WorldQuant BRAIN Alphathon. It asks an LLM for
an alpha idea, simulates it on BRAIN, feeds the failing gates back to the model,
and repeats until an alpha passes all 8 submission gates — or the budget runs out.

**It never submits.** Reaching 8/8 prints a submit command and stops. Spending a
competition slot stays an explicit, separate action you take yourself.

## How it works

![Pipeline architecture](docs/architecture.svg)

Context files steer the model. The guard rejects unusable or duplicate candidates
before they cost a simulation. BRAIN returns the alpha and its self-correlation,
the evaluator scores all 8 gates, and anything short of 8/8 goes back to the model
with the failing gates and the iteration history attached.

<details>
<summary>The same pipeline as editable Mermaid source</summary>

```mermaid
flowchart TD
    subgraph CTX["Context, re-read on every model call"]
        C1["CLAUDE.md<br/>gates, settings, strategy"]
        C2["memory.md<br/>patterns, family map, log"]
        C3["submitted-alphas.md<br/>correlation hazards"]
        C4["wq-brain-operators.md<br/>operators that exist"]
    end

    CTX --> LLM["LLM gateway<br/>generate_ideas / refine_alpha<br/>OpenAI-compatible or Ollama"]

    LLM -->|"candidate alphas"| GUARD{"AlphaGuard<br/>pre-flight"}

    GUARD -->|"unverified operator<br/>0.92+ overlap with a submitted alpha<br/>family already crowded"| REJ["rejected before simulating"]
    REJ -.->|"reason fed back<br/>into the next prompt"| LLM

    GUARD -->|"accepted"| SIM

    subgraph BRAIN["WorldQuant BRAIN API"]
        SIM["POST /simulations"] --> POLL["poll until COMPLETE<br/>honours Retry-After"]
        POLL --> ALPHA["GET /alphas/:id<br/>IS stats + checks"]
        ALPHA --> CORR["GET /alphas/:id/correlations/self<br/>gate 8"]
    end

    CORR --> NORM["normalize_alpha<br/>BRAIN wire format to gate shape"]
    NORM --> LOG[("run_logs/<br/>one JSON per iteration")]
    NORM --> EVAL{"GateEvaluator<br/>all 8 gates"}

    EVAL -->|"8 of 8"| REC["append to submitted-alphas.md<br/>so the next run sees it as a hazard"]
    REC --> STOP["STOP<br/>print the submit command"]
    STOP --> HUMAN(["you decide:<br/>submit-ready --confirm SUBMIT"])

    EVAL -->|"fewer than 8"| SCORE["score candidate<br/>gates passed, then<br/>nearness to the blocking gate"]
    SCORE --> BUDGET{"simulation<br/>budget left?"}
    BUDGET -->|"yes, refine the leader"| LLM
    BUDGET -->|"no"| EXH["report best reached<br/>and which gate blocked"]

    classDef human fill:#1f6feb,stroke:#1f6feb,color:#fff
    classDef stop fill:#238636,stroke:#238636,color:#fff
    class HUMAN human
    class STOP,REC stop
```

</details>

**The loop never submits.** Reaching 8/8 records the alpha and prints a command;
spending a competition slot is always a separate action you take yourself.

Three things in the diagram are worth calling out:

- **The guard runs before BRAIN, not after.** Operator validation and novelty
  checks are free; simulations are not. A candidate that reuses a submitted
  alpha is rejected without spending quota.
- **Rejections feed back into the prompt.** A guard rejection or an API error
  becomes input to the next refinement call, so the model can avoid repeating it
  rather than producing the same rejected expression again.
- **Gate 8 comes from a separate endpoint.** Self-correlation is computed
  asynchronously by BRAIN and fetched independently of the IS statistics.

## The 8 gates

Turnover > 1% and < 70%, weight well distributed, competition eligibility,
Sharpe >= 1.25, Fitness >= 1.0, sub-universe Sharpe >= 0.01, and self-correlation
< 0.70 against every alpha you have already submitted.

## Requirements

- Python 3.11+
- A WorldQuant BRAIN account
- An LLM provider credential (or Ollama for local inference)

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
```

Copy the four template files and fill them in:

```powershell
Copy-Item .env.example .env
Copy-Item CLAUDE.example.md CLAUDE.md
Copy-Item memory.example.md memory.md
Copy-Item submitted-alphas.example.md submitted-alphas.md
```

- **`.env`** — BRAIN credentials and your LLM provider. Never commit it.
- **`CLAUDE.md`** — gates, default settings, and strategy. The main lever on what
  the agent proposes.
- **`memory.md`** — your family map, measured parameter effects, running log.
- **`submitted-alphas.md`** — every alpha you (and your team) have submitted.
  The guard treats each as a correlation hazard.

These four are gitignored: they hold your own research and credentials.

Verify the setup:

```powershell
wq-agent providers test
wq-agent brain auth-check
```

`RUNBOOK.md` has the full step-by-step, including a troubleshooting table.

## Usage

Generate a new alpha and refine it toward 8/8:

```powershell
wq-agent loop --candidate-count 3 --max-iterations 4
```

Refine an alpha you already have:

```powershell
wq-agent loop --seed-expression "<expression>" --max-iterations 4
```

Simulate once — the cheapest way to test an idea:

```powershell
wq-agent brain simulate --expression "<expression>"
```

Sweep a setting without touching the expression:

```powershell
wq-agent brain simulate --expression "<expression>" --setting decay=18 --setting neutralization=SECTOR
```

### Flags

| Flag | Meaning |
|---|---|
| `--candidate-count N` | fresh ideas generated and simulated in the seed round |
| `--max-iterations N` | refinement simulations; `0` means unlimited |
| `--family-limit N` | reject a candidate if more than N submitted alphas share its family; a high value effectively disables the check |
| `--max-refine-failures N` | consecutive failed refinements before giving up (default 5) |
| `--seed-expression "..."` | refine this alpha instead of generating one |
| `--no-record` | do not append an 8/8 alpha to `submitted-alphas.md` |
| `--setting KEY=VALUE` | override a simulation setting (`brain simulate`, repeatable) |

Simulation cost of a loop run is `candidate-count` plus up to `max-iterations`.

## Mock mode

Exercise the whole loop without spending BRAIN quota:

```powershell
$env:WQ_BRAIN_MOCK_RESULT_PATH = "tests\data\simulation_result.json"
```

The client replays a canned payload regardless of the expression sent, so alpha
ids always come back as `MOCK0001`. Clear the variable (`= ""`) to go live.

## Method

When self-correlation and another gate both fail, **fix self-correlation first
and overshoot it** — drive it to roughly 0.64 rather than settling for 0.699. The
margin you buy is the budget for fixing the other gate. Then recover fitness with
settings and in-expression constants.

Self-correlation is driven by *which* signal you trade, so changing it means
changing the construction, grouping, confirmation leg or sign — not decay or
truncation. Fitness responds to decay (sweep both directions; the peak varies by
alpha), the `signed_power` exponent (which moves Sharpe, not returns),
neutralization level, and any numeric constant in the expression.

`prompts/near-miss-parameter-sweep.md` is a standalone prompt for this, usable
with any model.

## Submitting

The loop prints the command and stops:

```powershell
wq-agent submit-ready --alpha-id <ALPHA_ID> --confirm SUBMIT
```

**The submit endpoint has not been verified against live BRAIN.** It is built
from the same API shapes as the rest of the client, which are verified, but
submission is irreversible and spends a competition slot. Submitting through the
BRAIN website is the safer route until someone confirms this path works.

After submitting, make sure the alpha is in `submitted-alphas.md`, or the guard
and your next run will be blind to it as a correlation hazard.

## Layout

| Path | What |
|---|---|
| `src/wq_alpha_agent/` | the package: loop, BRAIN client, LLM gateways, guard, evaluator, recorder |
| `RUNBOOK.md` | step-by-step operation and troubleshooting |
| `prompts/` | standalone prompts usable with any model |
| `run_logs/` | one JSON per iteration, plus summaries for 8/8 runs (gitignored) |
| `tests/` | unit tests and the mock simulation payload |

## Disclaimer

Research tooling, not financial advice. It reasons about alpha expressions and
talks to your own BRAIN account; it does not trade. You are responsible for what
you submit and for following your competition's rules.


## Unsubmitted queue and safe manual submission

A candidate that passes all eight local gates is saved to
`run_logs/unsubmitted_alphas.json`. It is **not** added to `submitted-alphas.md`
until BRAIN confirms a successful submission.

- `wq-agent unsubmitted` lists locally qualified candidates.
- `wq-agent submit-ready --alpha-id ID --confirm SUBMIT` checks the saved 8/8
  evaluation, re-fetches all eight official BRAIN checks, and then makes one
  submission POST after explicit confirmation.
- The local ledger in `run_logs/submission_ledger.json` allows at most five
  confirmed successful submissions per calendar day in Africa/Nairobi time.
  Simulations and Unsubmitted candidates are not capped.
- A submission with an uncertain response is never automatically retried. It
  blocks further submissions until you check that alpha in BRAIN, then run
  `wq-agent reconcile-submission --alpha-id ID --confirmed-success` or
  `--confirmed-not-submitted` as appropriate. Use these only after checking
  the actual BRAIN status.
- `submitted-alphas.md` is updated only for confirmed successful submissions.
