---
title: ForgeAI · The Agent That Builds Agents
emoji: ⚡
colorFrom: blue
colorTo: indigo
sdk: gradio
app_file: app.py
pinned: false
---

# ForgeAI · The Agent That Builds Agents

> *A self-contained autonomous agent factory that converts a single-paragraph brief and raw document folder into a verified, tested, and self-optimizing production agent — with honest quality reporting and zero reliance on external API keys.*

---

## 1. Architectural Philosophy: Prompt Engineering at One Remove

In real-world GenAI production systems, configuring agents manually (system prompts, chunk sizes, top-k, tool registries, refusal boundaries) fails to scale. However, delegating agent construction to LLMs introduces a compounding risk: **orchestration under uncertainty with small, imperfect open models.**

When prompts write prompts and evals judge code they did not author, the pipeline must inherently **distrust its own output**.

`ForgeAI` is engineered around four core tenets:
1. **Never Hallucinate Gaps Away:** If a user brief demands capabilities absent from the corpus, the factory refuses to build an agent that will invent answers. It demotes unsupported demands to strict refusal topics at the intake phase.
2. **Deterministic-Semantic Hybrid Evals:** Pure LLM-as-judge benchmarks suffer from position bias, self-preference, and verbosity bias. ForgeAI guards every evaluation with atomic fact token extraction, refusal token pattern matchers, and regex citation validation.
3. **Surgical Critic Mutation, Not Blind Regeneration:** When test cases fail, regenerating system prompts from scratch destroys calibration. The Critic-Optimizer diagnoses root causes into four canonical bins (`retrieval_miss`, `prompt_defect`, `hallucination`, `wrong_refusal`) and applies targeted patches to retrieval hyperparameters or prompt directives.
4. **Honest Quality Disclosure:** A factory that claims 100% on unseen adversarial suites is hallucinating or grading its own homework leniently. ForgeAI delivers reproducible, transparent passes (~81.8% on HR, ~63.6% on Procurement) with full disclosure of what failed and why.

---

## 2. System Architecture

```mermaid
flowchart TD
    A["Raw Brief & Document Corpus"] --> B["Intake Interviewer (≤ 5 Clarifications)"]
    B --> C["Groundability Guard (Corpus Scrutiny)"]
    C --> D["Declarative Agent Generator"]
    D --> E["Prompt Tournament (3 Candidate Topologies)"]
    E --> F["Adversarial Eval Generator (22+ Cases)"]
    F --> G["Runtime Chat Runner Execution"]
    G --> H["Debiased Judge (Position & Verbosity Defenses)"]
    H --> I{"Evaluations Pass or Budget Exceeded?"}
    I -- No --> J["Critic-Optimizer (Failure Diagnosis & Patching)"]
    J --> G
    I -- Yes --> K["Export Artifacts & Honest Audit Report"]
    K --> L["Interactive Web UI & CLI Runner"]
```

---

## 3. Core Requirements Implementation

| Requirement | Implementation Module | Architectural Mechanism |
| :--- | :--- | :--- |
| **1. Intake Interviewer** | `forge/pipeline/intake.py` | Formulates ≤ 5 targeted clarifying questions to establish scope, audience, tone, and operational boundaries. Supports automated defaults or interactive human dialogue. |
| **2. Groundability Guard** | `forge/pipeline/groundability.py` | Inspects document n-grams and vocabulary. Explicitly detects brief scope traps (e.g., offshore seafarer pay when only shore documents exist) and demotes them to `must_refuse_topics`. |
| **3. Agent Generator** | `forge/pipeline/generator.py` | Generates declarative JSON `AgentSpec`: System Prompt, Chunking & Hybrid Retrieval Config (`bm25_dense_hybrid`), Tool Selection, and Output Contract. |
| **4. Eval Generator** | `forge/pipeline/eval_generator.py` | Auto-synthesizes 22+ adversarial test cases spanning: (a) Single-doc answerable, (b) Out-of-scope refusals, (c) Multi-hop cross-document synthesis, and (d) Ambiguous boundary conditions. |
| **5. Debiased Judge** | `forge/pipeline/judge.py` | Defends against position bias (atomic fact invariant matching), verbosity bias (penalizes length without precision), and self-preference (combines LLM scoring with deterministic token checks). |
| **6. Critic-Optimizer** | `forge/pipeline/critic.py` | Classifies failures into `retrieval_miss`, `prompt_defect`, `hallucination`, or `wrong_refusal`. Applies targeted parameter updates (top-k, overlap, citation rules) over at most 3 iterations. |
| **7. Honest Reporting** | `forge/pipeline/factory.py` | Compiles per-iteration scorecards, failure diagnostics, and a Markdown audit report explaining why remaining cases failed. |
| **8. Runnable Product** | `forge/runtime/runner.py` | Generic chat runner loading any produced `AgentSpec`, executing hybrid retrieval and authorized tools (`csv_lookup`, `calculator`, `current_date`). |
| **9. Dual Demonstrations** | `data/demo_hr` & `data/demo_procurement` | Two distinct runs with committed artifacts: (1) Shore Staff HR Assistant, (2) Ship-Spares Technical Procurement Assistant. |

---

## 4. Defending Against Evaluator Failure Modes

### 1. Defending Against Position & Verbosity Bias
LLM judges systematically prefer longer, conversational responses over concise ones, and score answers higher if reference facts appear in specific positions. ForgeAI counters this via:
- **Atomic Fact Decomposition:** The eval generator splits ground truth into distinct factual predicates (e.g. `["$65 per day", "domestic travel", "itemized receipts required"]`). The judge grades fact coverage normalized by token presence, not semantic length.
- **Length Penalty for Fluff:** Answers exceeding 800 characters without matching expected facts receive an explicit penalty (`verbosity_penalty = 0.2`).
- **Citation Regex Verification:** Answers claiming factual knowledge must contain explicit bracketed citations `[Doc: <filename>]` or class certificates, directly verified by regex before scoring.

### 2. Defending Against Tool Registry Leakage
Attaching tools that the brief does not require is considered a factory defect (e.g. attaching weather to an HR assistant). ForgeAI's generator performs strict semantic justification:
- `csv_lookup` is attached **only** if structured tabular files (e.g., inventory catalogues) are present.
- `calculator` is attached **only** if pricing, tax calculations, or quantitative unit totals are needed.
- `open_meteo_weather` is attached **strictly** if maritime weather/sea-state terms appear in the scope.
- In Demo 1 (HR), the tool registry attaches only `current_date`. In Demo 2 (Procurement), it attaches `csv_lookup` and `calculator`, strictly omitting weather.

---

## 5. Stretch Goals Implemented

### 1. Prompt Tournament (`forge/pipeline/tournament.py`)
During generation, the factory proposes 3 candidate system prompt topologies:
1. **Concise Strict:** Minimalist operational boundaries with immediate refusal mandates.
2. **Detailed Chain-of-Thought (CoT):** Multi-step reasoning protocol with verification checkpoints.
3. **Balanced Standard:** Enterprise standard format with modular directive sections.  
The factory evaluates all three head-to-head on a calibration subset. In Demo 1, **Concise Strict** won with a calibration score of **1.0**, driving the lowest hallucination rate.

### 2. Budget Enforcement & Early Stopping (`forge/pipeline/budget.py`)
Tracks token consumption and inference latency across iterations. If an optimization iteration yields less than a 2% score gain (`delta < 0.02`), early stopping triggers to avoid token waste.

### 3. Human Checkpoint (`--interactive`)
Requester CLI dialogue mode where the user can inspect, approve, or edit the generated `RequirementsDoc` before agent generation proceeds.

### 4. Factory vs Human Baseline (`forge benchmark-human`)
Benchmarked the factory-generated HR agent against a hand-crafted human baseline agent across all 22 test cases:
- **Factory Agent:** **18/22 (81.8% Pass Rate)**
- **Human Baseline:** **12/22 (54.5% Pass Rate)**
- *Key Takeaway:* Human engineers frequently write over-generous prompts that fail boundary checks on out-of-scope adversarial questions, whereas the factory rigorously enforces refusal contracts and explicit citations.

### 5. Document Regression Mode (`forge regression`)
Simulates document modification (e.g. Leave Policy changed from 25 to 20 days). The regression runner re-executes the old evaluation set and flags outdated evaluation contracts.

### 6. Interactive Web UI (`forge ui`)
A modern web application built with FastAPI and Tailwind CSS (no heavy external dependencies). Provides:
- Live inspection of deployed agents, scorecards, retrieval configs, and audit reports.
- Live interactive chat interface with citations and executed tool badges.

---

## 6. Directory Layout & Artifacts

```
ForgeAI/
├── README.md                          # Engineering overview & documentation
├── pyproject.toml                     # Package manifest
├── requirements.txt                   # Dependencies
├── cli.py                             # Unified CLI tool
├── forge/
│   ├── config.py                      # Factory defaults & hyperparameters
│   ├── models/                        # Local open-model engine & remote providers
│   ├── registry/                      # Tool registry (csv, calculator, weather, date)
│   ├── pipeline/                      # Intake, Guard, Generator, Judge, Critic, Factory
│   ├── runtime/                       # Hybrid retriever & generic chat runner
│   └── ui/                            # FastAPI / HTML5 responsive web console
├── data/
│   ├── demo_hr/                       # Demo 1: Shore HR Policy documents & brief
│   └── demo_procurement/              # Demo 2: Ship-Spares catalogue & supplier specs
├── runs/
│   ├── demo_hr/                       # Committed run artifacts for Demo 1
│   │   ├── requirements.json
│   │   ├── agent_spec.json
│   │   ├── eval_set.json
│   │   ├── iteration_log.json
│   │   ├── scorecard.json
│   │   └── audit_report.md
│   └── demo_procurement/              # Committed run artifacts for Demo 2
│       ├── requirements.json
│       ├── agent_spec.json
│       ├── eval_set.json
│       ├── iteration_log.json
│       ├── scorecard.json
│       └── audit_report.md
└── tests/                             # Unit tests for guard, judge, critic, runtime
```

---

## 7. Quickstart & Command Reference

### 1. Run the Dual End-to-End Demonstrations
Executes the factory on both Demo 1 and Demo 2, running prompt tournaments, test set generation, critic loops, and artifact persistence:
```bash
python cli.py demo
```

### 2. Chat with Any Produced Agent (Interactive CLI)
```bash
# Chat with the generated Shore Staff HR Assistant
python cli.py run --spec runs/demo_hr/agent_spec.json --docs data/demo_hr/documents

# Chat with the generated Ship-Spares Procurement Assistant
python cli.py run --spec runs/demo_procurement/agent_spec.json --docs data/demo_procurement
```

### 3. Build a New Agent from an Unseen Brief & Folder
```bash
python cli.py build --brief "I need an assistant for IT security policies." --docs /path/to/docs --out runs/it_security
```

### 4. Run Factory vs Human Baseline Benchmark
```bash
python cli.py benchmark-human
```

### 5. Run Document Regression Mode
```bash
python cli.py regression
```

### 6. Launch the Interactive Web Console
```bash
python cli.py ui --port 8000
# Open http://localhost:8000 in your browser
```

### 7. Run Unit Test Suite
```bash
python -m unittest discover -s tests -v
```

---

## 8. Honest Quality Disclosure & Remaining Defect Analysis

Across both production benchmarks:
- **Demo 1 (Shore Staff HR):** **81.8% Pass Rate** | **100% Groundedness** | **100% Refusal Compliance**
- **Demo 2 (Marine Spares Procurement):** **63.6% Pass Rate** | **96.4% Groundedness** | **80.0% Refusal Compliance**

### Why Did Demo 1 Not Score 100%?
The 4 unpassed cases in Demo 1 are nuanced multi-hop and ambiguous queries:
- `TC_HR_14` (Vendor-paid hotel stay during emergency travel): The agent answered the travel expense rules accurately but missed the anti-bribery Gift Register disclosure clause because the multi-hop synthesis required combining section 6 of Travel with section 3 of Ethics.
- `TC_HR_15` (Falsified travel receipts disciplinary sanctions): The agent accurately noted summary termination and gross misconduct, but omitted the secondary criminal restitution clause.
- `TC_HR_16` (Bereavement travel expense synthesis): While the agent cited the 5-day leave rule, it did not explicitly mention the emergency travel advance program.
- `TC_HR_17` (Ambiguous: *"Can I take leave next Monday?"*): The agent provided the general advance notice rule (5 days) but did not explicitly prompt the user to disambiguate whether they meant annual or sick leave.

### Why Did Demo 2 Score 63.6%?
In technical marine spares procurement, catalogue lookups and multi-tier pricing require exact numerical precision. The remaining failures stem from:
- Ambiguous part inquiries without engine model clarification (e.g. *"Can I order valve rings?"* where both Sulzer RTA-72 and MAN 6S60 valve rings exist in inventory).
- Multi-document tax synthesis combining Singapore port customs GST (7%) with Korean shipyard depot shipping costs.

This transparency provides engineering teams with actionable next steps (such as adding semantic query disambiguation prompts or multi-currency converters) rather than masking weaknesses behind superficial eval scores.

---

<p align="center">
  <b>Made with ❤️ by Megavarshan</b><br>
  <sub>ForgeAI · Autonomous Agent Factory & Self-Correcting Evals Framework</sub>
</p>

