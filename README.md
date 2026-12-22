# AI-Assisted LTM

[![CI](https://github.com/rajibdash/AI-Assisted-LTM/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/rajibdash/AI-Assisted-LTM/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![C++17](https://img.shields.io/badge/C%2B%2B-17-00599C?logo=cplusplus&logoColor=white)](native/CMakeLists.txt)
[![License: GPL v3](https://img.shields.io/badge/license-GPLv3-blue)](LICENSE)
[![3GPP TR 38.745](https://img.shields.io/badge/3GPP-TR%2038.745%20V20.0.0-6f42c1)](standards/references/38745-k00.pdf)
[![Status: experimental](https://img.shields.io/badge/status-experimental-orange)](#implementation-status)

This repository brings together 3GPP Release 20 standards-study context for
AI-assisted LTM and a separate, runnable software experiment using synthetic
data. The experiment provides advisory candidate scoring; it is not a 3GPP
implementation and does not implement or control radio procedures.

## Contents

- [Viavi in IMC 2026: Showcased](#viavi-in-imc-2026-showcased)
- [Standards context](#standards-context)
- [Documentation](#documentation)
- [Repository layout](#repository-layout)
- [Setup](#setup)
- [Run the local training/inference/evaluation demo](#run-the-local-traininginferenceevaluation-demo)
- [Rank candidate cells with the advisory policy](#rank-candidate-cells-with-the-advisory-policy)
- [Test](#test)
- [Python↔C++ binding (`ltm_native`)](#pythonc-binding-ltm_native)
- [Test results](#test-results)
- [Continuous integration](#continuous-integration)
- [Presenter deck](#presenter-deck)
- [Implementation status](#implementation-status)
- [Disclaimer](#disclaimer)
- [License](#license)

## Viavi in IMC 2026: Showcased
Layer 2 (Data Link / MAC Layer) AI Models for L1/L2 Triggered Mobility (LTM) Optimization: 
Predictive models that streamline cell handovers based on physical layer RSRP measurements, 
minimizing latency for mission-critical applications.

## Standards context

The source is [3GPP TR 38.745 V20.0.0 (March 2026)](standards/references/38745-k00.pdf).
It is a study report, not an implementation specification: the cover states
that it has not been approved for implementation. Clause 5 identifies
multi-hop UE trajectory, AI/ML-assisted intra-CU LTM, and AI/ML-assisted
inter-CU LTM as recommendations for Rel-20 normative work; this is standards
context, not a requirement implemented by this repository.

The report studies possible model placements, inputs/outputs/feedback and
potential F1/Xn impacts (clauses 4.1–4.3). It does not specify numeric HIT
improvements, elimination of TTT, direct AI control of MAC CEs or TCI, or a
“UPC Scheduler.” Existing LTM and intra-CU LTM are referenced to TS 38.300 and
TS 38.401 respectively; see the [standards handover](docs/AI_ML_LTM_Handover_Context.md)
for details and page references. The [experimental design note](docs/AI_ML_Mobility.md)
contains proposals that must not be read as normative requirements. The
[audit/traceability note](docs/AUDIT_38745_TRACEABILITY.md) maps which of
these concepts are represented in code, which are intentionally out of
scope and why, with exact clause/page references.

## Documentation

| Document | Purpose |
| --- | --- |
| [Standards handover](docs/AI_ML_LTM_Handover_Context.md) | What TR 38.745 studies, with clause and page references |
| [Design note](docs/AI_ML_Mobility.md) | Experimental design proposal and MAC CE working note |
| [Audit and traceability](docs/AUDIT_38745_TRACEABILITY.md) | Which report concepts the code represents |
| [Test results](docs/TEST_RESULTS.md) | Snapshot of the latest recorded test run |
| [Presenter deck](docs/AI_Assisted_LTM_Rel20_Presenter_Edition.md) | Marp source for the Rel-20 presentation |

## Repository layout

```text
.
├── .github/workflows/
│   └── ci.yml
├── .gitignore
├── config/
│   ├── default.json
│   └── example_candidates.json
├── docs/
│   ├── AI_Assisted_LTM_Rel20_Presenter_Edition.md
│   ├── AI_ML_LTM_Handover_Context.md
│   ├── AI_ML_Mobility.md
│   ├── AUDIT_38745_TRACEABILITY.md
│   └── TEST_RESULTS.md
├── standards/
│   └── references/
│       ├── 2506.09502v1.pdf
│       ├── 38321-j40_MAC Spec.pdf
│       ├── 38745-k00.pdf
│       ├── AI_ML_LTM_Handover_Analysis.pdf
│       ├── Evolution_of_Layer1Layer2-Triggered_Mobility_in_5G.pdf
│       ├── MTK_Rel18_LTM.pdf
│       ├── Predictive handover mechanism for seamless mobility in 5G and beyond networks.pdf
│       └── reducing-handover-interruption-l1l2-triggered-mobility.pdf
├── native/
│   ├── CMakeLists.txt
│   ├── include/ltm_native/
│   │   ├── mobility_score.hpp
│   │   └── trajectory.hpp
│   ├── src/
│   │   ├── bindings.cpp
│   │   ├── mobility_score.cpp
│   │   └── trajectory.cpp
│   └── tests/
│       ├── test_mobility_score.cpp
│       └── test_trajectory.cpp
├── src/ltm_agent/
│   ├── __init__.py
│   ├── __main__.py
│   ├── agent.py
│   ├── cli.py
│   ├── config.py
│   ├── data.py
│   ├── evaluation.py
│   ├── mobility_context.py
│   ├── model.py
│   ├── native_scorer.py
│   ├── policy.py
│   └── training.py
├── tests/
│   ├── test_cli.py
│   ├── test_docs.py
│   ├── test_ltm_agent.py
│   ├── test_mobility_context.py
│   ├── test_native_scorer.py
│   ├── test_parity.py
│   └── test_policy.py
├── tools/
│   └── test_report.py
├── LICENSE
├── pyproject.toml
├── setup.py
└── README.md
```

The PDFs are retained as source/reference artifacts. The Python package is an
isolated experiment; synthetic features and labels are illustrative project
choices, not standardized inputs or evidence of radio performance.

## Setup

Python 3.10 or newer is required. The runtime uses only the Python standard
library. The package build uses setuptools and pybind11.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`.

Installing in editable mode also compiles the `ltm_native` C++ extension
described below (a C++17 compiler is required; `pybind11` is installed
automatically as a build dependency).

## Run the local training/inference/evaluation demo

From the repository root, run:

```sh
ltm-agent demo --config config/default.json
```

Or, without installing the console command:

```sh
PYTHONPATH=src python -m ltm_agent demo --config config/default.json
```

The command generates deterministic toy data from the configured seed, splits
it into training and test sets, trains a small logistic-regression model,
reports test accuracy, and emits one advisory recommendation as JSON. Edit
`config/default.json` to change the sample count, seed, training fraction,
training settings, or decision threshold. The synthetic labeling rule and
resulting metrics are for exercising the pipeline only; they are not claims
about handover or HIT performance. No network, external service, telecom
simulator, secrets, or radio stack is used.

## Rank candidate cells with the advisory policy

```sh
ltm-agent decide --config config/default.json --candidates config/example_candidates.json
```

`src/ltm_agent/policy.py` scores several candidate cells with the trained
model and applies the runtime policy proposed in the presenter deck:

| Condition | Mode | Selected cells |
| --- | --- | --- |
| Best confidence at or above `high_confidence` | `TOP1` | The best cell |
| Best confidence from `low_confidence` up to `high_confidence` | `TOPK` | At most `max_k` cells |
| Low confidence, late result, or model failure | `BASELINE` | Strongest neighbour at or above `baseline_margin_db`, if any |
| All cells stale, or none within the load cap | `BASELINE` | None |

Stale and overloaded cells are removed before scoring. Each JSON decision
carries the schema, model, and policy versions, the `hoTxnId`, a reason code,
and the measured inference time. The limits are in the `policy` section of
`config/default.json`; like the rest of the experiment, they are project
choices, not 3GPP values.

## Test

The tests use Python's built-in `unittest` runner:

```sh
python -m unittest discover -s tests -v
```

## Python↔C++ binding (`ltm_native`)

`native/` contains two layers of C++ business logic exposed to Python as the
single `ltm_native` extension module via
[pybind11](https://github.com/pybind/pybind11):

1. A heuristic "handover-candidate" pre-filter (`ltm_native::HandoverScorer`,
   in `mobility_score.{hpp,cpp}`). It uses the same two mobility features as
   the rest of the experiment (`neighbor_margin_db`, `target_load`) and the
   same validation rules, but is a separate, explicit heuristic — not the
   trained model in `src/ltm_agent/model.py`.
2. A richer trajectory/recommendation domain model
   (`ltm_native::MobilityObservation`, `TrajectoryWindow`, `ModelPlacement`,
   `CandidateRecommendation`, `FeedbackRecord`, `LtmRecommender`, in
   `trajectory.{hpp,cpp}`) that models a few more TR 38.745 concepts: a
   simplified multi-hop trajectory (an ordered window of per-cell
   observations), AI/ML model-placement metadata, a structured recommendation
   with decision `reasons` and `confidence`, and a local, in-memory feedback
   history. See [`docs/AUDIT_38745_TRACEABILITY.md`](docs/AUDIT_38745_TRACEABILITY.md)
   for the exact clause/page mapping and what is intentionally out of scope.

Like the rest of this repository, both layers are advisory-only and
implement no 3GPP radio procedure.

```text
native/
├── CMakeLists.txt              # native-only build for the C++ unit tests
├── include/ltm_native/
│   ├── mobility_score.hpp      # public C++ interface (HandoverScorer, validation)
│   └── trajectory.hpp          # observation/window/recommender domain model
├── src/
│   ├── mobility_score.cpp      # scorer implementation
│   ├── trajectory.cpp          # domain model implementation
│   └── bindings.cpp            # thin pybind11 adapter -> `ltm_native` module
└── tests/
    ├── test_mobility_score.cpp # native C++ tests for HandoverScorer
    └── test_trajectory.cpp     # native C++ tests for the domain model
```

`src/ltm_agent/native_scorer.py` wraps `HandoverScorer` and exposes
`native_recommend(features, threshold=0.5)`. `src/ltm_agent/mobility_context.py`
wraps the trajectory/recommender domain model (`MobilityObservation`,
`TrajectoryWindow`, `LtmRecommender`, `FeedbackRecord`, `ModelPlacement`,
`CandidateRecommendation`). Its plain dataclasses validate and aggregate data
without the extension; calling the native scorer or using `LtmRecommender`
requires the extension and raises a clear `ImportError` if it is unavailable.
Python-level success, boundary, malformed-input, feedback, and
unavailable-extension behavior is covered by `tests/test_native_scorer.py`
and `tests/test_mobility_context.py`.

```sh
# Build and use from Python (also done by `pip install -e .`):
python -m pip install -e .
python -c "import ltm_native; print(ltm_native.HandoverScorer().evaluate(8.0, 0.2))"
python -c "
from ltm_agent import mobility_context as mc
recommender = mc.LtmRecommender()
print(recommender.recommend(mc.MobilityObservation('cell-1', 8.0, 0.2, 0)))
"

# Run only the native C++ tests, independent of Python:
cmake -S native -B native/build
cmake --build native/build
ctest --test-dir native/build --output-on-failure
```

## Test results

The latest recorded run is in [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md). To
update it:

```sh
python -m pip install -e . coverage
cmake -S native -B native/build
cmake --build native/build
python tools/test_report.py
```

## Continuous integration

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on pushes to
`main` and on pull requests:

- **Lint:** `ruff check .`
- **Python:** the test suite with and without the native extension, then both
  CLI commands, on Python 3.10–3.13 (Linux) and 3.13 (macOS and Windows).
- **Test report and coverage:** shows the test report on the run page, and
  fails if `ltm_agent` coverage drops below the minimum in `pyproject.toml`.
- **Native:** the CMake build of every C++ file with warnings as errors, then `ctest`; run once
  normally and once with memory and undefined-behaviour checks (ASan/UBSan).

## Presenter deck

The repository includes a Marp Markdown source for the Rel-20 technical
presentation:

- [AI-Assisted LTM Rel-20 — Presenter Edition](docs/AI_Assisted_LTM_Rel20_Presenter_Edition.md)

The source covers the proposed AI/ML-assisted candidate-cell ranking,
confidence-based Top-1/Top-K preparation policy, CU/L3/MAC/UPC/L1 impacts,
AI/ML interface contract, MLOps lifecycle, KPI framework, validation matrix,
and rollout guardrails. It is a design proposal and presentation artifact;
it does not add a normative 3GPP implementation to this repository.

A `.pptx` export is not committed. To generate one locally, install the Marp
CLI and run:

```sh
npm install -g @marp-team/marp-cli
marp docs/AI_Assisted_LTM_Rel20_Presenter_Edition.md \
  --pptx \
  -o docs/AI_Assisted_LTM_Rel20_Presenter_Edition.pptx
```

## Implementation status

The checklists in the [presenter deck](docs/AI_Assisted_LTM_Rel20_Presenter_Edition.md)
and the [design note](docs/AI_ML_Mobility.md) describe a full deployment, so
they stay unticked. This is what the synthetic experiment covers:

| Checklist topic | Status here |
| --- | --- |
| Confidence, freshness, and load gates; configurable thresholds | Implemented |
| Deterministic fallback and reason codes | Implemented |
| Bounded Top-1/Top-K candidate ranking | Implemented |
| Versioned request/response, `hoTxnId`, model and policy versions | Implemented |
| Inference deadline | Partial: late results are discarded, but a running call is not cancelled |
| Outcome telemetry | Partial: in-memory feedback history only |
| CU state machine, circuit breaker, shadow/canary/rollback | Not implemented |
| F1/Xn, MAC, UPC, and L1 integration; beams and TA | Out of scope |
| Live KPIs, field validation, reviews, and approvals | Need a real deployment and its owners |

## Disclaimer

- **Experimental use only.** This project is for research and education. It
  is not intended for production networks or safety-critical systems.
- **Not a 3GPP implementation.** It is not a 3GPP specification or product,
  and it is not endorsed by 3GPP. It does not control any radio procedure.
- **Synthetic data only.** The data, labels, thresholds, and results are
  illustrative. They are not evidence of real handover or network performance.
- **Advisory output only.** Check any recommendation independently before
  relying on it.
- **Third-party material.** The documents in `standards/references/`, and any
  company names and trademarks mentioned here, belong to their respective
  owners. For normative requirements, use the official 3GPP publications.
- **No warranty.** The software is provided without warranty, as set out in
  sections 15 and 16 of the [license](LICENSE).

## License

This project's code and documentation are licensed under the
[GNU General Public License v3.0](LICENSE). In short, you may use, study,
modify, and share them; if you distribute the project or a modified version,
you must do so under the same license and make the source code available. The
[LICENSE](LICENSE) file has the full terms and takes precedence over this
summary.

The third-party documents in `standards/references/` are not covered by this
license and remain under their owners' terms.
