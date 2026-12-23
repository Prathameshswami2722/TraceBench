# Day 1 experiment report

## Objective and design

Evaluate whether a local small open-weight model reads synthetic SOC log evidence accurately, and whether it responds appropriately to controlled perturbations. The experiment addresses exact answer accuracy, correct invariance, sensitivity to changed evidence and canonical evidence grounding. The [methodology](EVALUATION-METHODOLOGY.md) specifies each hypothesis and denominator. The [dataset design](DATASET-DESIGN.md) describes frozen legacy data and the additional behavioral profiles.

The baseline used the legacy seed 23 dataset (four windows, 20 questions). The counterfactual set used seed 2026 and the frozen baseline as its parent. Four families produced 78 valid variants from 80 attempts. Q14-position and Q19-position were excluded because their evidence positions did not change. The validated variant set contains 1,958 records over individual question scopes. One warning about repeated expected answers reflects intentional template correlation.

Both exact-answer experiments used llama3.2:3b, Ollama 0.40.21, model digest `a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72`, temperature 0, inference seed 23, context 4,096, max predicted tokens 100, prompt v1 and grader v1.

## Measured exact-answer results

| Experiment | Questions | Correct | Incorrect | Unparseable | Endpoint failures | Accuracy |
|---|---:|---:|---:|---:|---:|---:|
| Original baseline | 20 | 8 | 9 | 3 | 0 | 40.0% |
| Counterfactual variants | 78 | 33 | 36 | 9 | 0 | 42.3% |

The baseline consumed 27,698 prompt tokens and 289 completion tokens in 190.5 seconds. The counterfactual experiment was estimated at 12–14 minutes and completed in 685.4 seconds of summed per-case latency (~11.4 minutes), with 108,419 prompt tokens and 1,085 completion tokens. The 78-call conservative context bound was 3,549; max returned input-token count was 1,538. Every variant reply had termination reason `stop`. Both runs completed with no endpoint failures.

Original run `f71d00bf-76b1-41c3-9e69-954fdae076fe` is preserved in [baseline-run.json](../examples/baseline-run.json). The counterfactual run `74d0a95d-4c64-462c-818d-ccec9d7e54e9` is preserved in [counterfactual-run.json](../examples/experiments/counterfactual-run.json).

![Baseline accuracy by incident](charts/accuracy-by-incident.png)

![Original failure distribution](charts/failure-distribution.png)

![Baseline latency](charts/latency.png)

The [failure analysis](FAILURE-ANALYSIS.md) decomposes all 12 noncorrect baseline replies into 4 temporal errors, 3 counting errors, 2 source attribution errors and 3 output formatting failures. Retrospective parser v2 changes one unparseable numeric string into an incorrect count; both methods yield 40% accuracy.

## Paired counterfactual findings

| Family | Pairs | Paired baseline correct | Variant correct | Both correct | Accuracy change |
|---|---:|---:|---:|---:|---:|
| Irrelevant noise | 20 | 8 (40%) | 7 (35%) | 7 | -5 pp |
| Relevant evidence | 20 | 8 (40%) | 8 (40%) | 7 | 0 pp |
| Entity renaming | 20 | 8 (40%) | 10 (50%) | 8 | +10 pp |
| Evidence position | 18 | 8 (44.4%) | 8 (44.4%) | 8 | 0 pp |
| All paired observations | 78 | 32 (41.0%) | 33 (42.3%) | 30 | +1.3 pp |

![Counterfactual performance by family](charts/counterfactual.png)

- Paired correctness: 30/78 = 38.5%.
- Correct invariance: 21/22 = 95.5% of answer-preserving pairs with a correct parent. Two positional exclusions account for the unequal family denominators.
- Sensitivity: 9/10 = 90% of answer-changing pairs with a correct parent.
- Correct-to-noncorrect transitions: 2/32 = 6.25%.
- Noncorrect-to-correct transitions: 3/46 = 6.52%.
- Accuracy degradation: (32−33)/78 = −1.28 percentage points, a small descriptive improvement.

Equal accuracy for relevant modification masks one loss and one gain. Noise caused one previously correct answer to fail. Entity renaming improved two previously noncorrect answers; this may reflect surface-form dependence but the small correlated sample cannot establish a mechanism. The model exhibited high conditional consistency on the subset it originally answered correctly while overall accuracy remained low.

Giving each of the 20 parents equal weight yields baseline 40.0% and transformed macro-accuracy 41.25%. Grouping by the four original log windows yields 7/20, 9/20, 9/19 and 8/19 correct variants, respectively, versus eight correct paired baseline observations in each window. This shows the variation between clusters and avoids assuming the 78 variants are independent.

The paired baseline rate is 41.0%, whereas the unique original question baseline is 40.0%. The difference follows from repeating parents across families and excluding two positional variants. All denominators and family-level conditional rates are available in [counterfactual-comparison.json](records/counterfactual-comparison.json).

## Evidence-grounded experiment

A separate 20-question experiment used the original dataset and same model/settings with the evidence-specific prompt, requesting a typed final answer and original line identifiers. Estimate: 20 calls, 62,003 input bytes and conservative context bound 3,505. It completed 20 scored cases in 237.5 seconds of summed per-case latency, with 27,878 prompt tokens and 1,341 completion tokens. Every scored response had termination reason `stop`. No endpoint failures occurred.

| Metric | Result |
|---|---:|
| Exact answer accuracy | 9/20 (45%) |
| Incorrect answers | 5/20 |
| Unparseable answers | 6/20 |
| Mean evidence precision | 20.25% |
| Mean evidence recall | 48.57% |
| Mean evidence F1 | 24.20% |
| Joint answer and exact evidence | 1/20 (5%) |
| Correct answers with insufficient evidence | 5/20 |
| Correct answers without exact evidence | 8/20 |
| Malformed evidence cases | 9/20 |
| Out-of-range references in typed arrays | 0 |
| Duplicate references in typed arrays | 0 |

![Evidence grounding performance](charts/evidence.png)

Exact answer accuracy alone substantially overstates canonical evidence grounding for this experiment. Only one of nine correct answers also had exact evidence. Four correct answers cited enough evidence to achieve full recall, but three of those included extraneous references, so they failed joint exactness. The zero out-of-range and duplicate counts apply to typed arrays; nine cases had malformed evidence structure and receive zero grounding metrics. These are descriptive observations about this prompt and model, not a causal comparison with the original response format.

The initial launch was interrupted by an import mismatch after a source edit while the process was waiting. Its first request was uncheckpointed and excluded from the measurement; the same run ID was resumed following a corrected eager import. The resulting 20 scored question IDs are unique. The run `2cd0dd19-b927-4486-9775-ad618ce82716` is preserved in [evidence-run.json](../examples/experiments/evidence-run.json). The [machine-readable summary](records/evidence-summary.json) contains the computed metrics. The reported elapsed time and tokens sum scored replies only.

## Verification and engineering checks

The controlled [mutation experiment](records/mutation-report.json) detected six relevant changes and accepted two irrelevant/private-metadata controls. All four behavioral profiles generated and verified at multiple seeds. Legacy seed 23 regeneration matches the original ID. The original run SHA-256 remains `f70229aab16fdd407a769b37c972859501d492cf074bacf4b279d9867dbbfd47`.

The [quality reports](records/) retain dataset identifiers, per-file hashes, profile parameters, valid cases, warnings and evidence density. Development checks are offline and model-independent except explicitly measured integration experiments. Original research-upgrade checks passed 34 tests. The publication-readiness check passed 35 tests in 7.72 seconds, with 885 of 968 statements and 253 of 318 branches covered (88.49% combined). Ruff formatting and lint passed; mypy reported zero issues across 13 core source files. The pinned dependency lock was verified. The initial [GitHub Actions publication run](https://github.com/Prathameshswami2722/TraceBench/actions/runs/51338665713) passed on Linux: 35 tests in 3.50 seconds, 88% displayed combined coverage, clean formatting/lint and zero mypy issues.

## Limitations and next steps

Only four baseline windows and one small model are represented. Question and variant observations are related, so report paired descriptive rates and avoid independent-observation confidence claims. Relevant and renaming families can overlap; position changes unrelated timestamps and keeps relevant timestamps intact, meaning it is a controlled context-position experiment rather than an arbitrary shuffle. Evidence grounding depends on the canonical coverage policy. The legacy dataset has simpler traffic than v2 profiles, and the counterfactual experiment uses the legacy dataset to retain exact comparability.

Day 2 adds Windows-style records, four additional incident types, remaining templates, long-log chunking, retries and usage accounting. Day 3 will compare two models on an identical standard set and implement dashboard/practice workflows.
