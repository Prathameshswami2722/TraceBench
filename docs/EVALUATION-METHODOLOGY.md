# Evaluation methodology

## Research questions

Can a local small language model answer exact log-reading questions? Does its correctness survive unrelated background events and changed evidence locations? Does it follow relevant changes and consistent entity renaming? Can it cite the evidence needed for its final answer?

Hypotheses: unrelated noise and position should preserve correct answers; changed evidence should lead to corresponding changed answers. Entity renaming should preserve or transform answers according to the observable entity. A model can answer correctly without sufficient evidence, so grounding is a separate experiment.

## Baseline and variants

Freeze the original 20 questions and prompts, model digest, temperature 0, seed 23, context 4,096 and output allowance 100. Generate four controlled families:
- Noise: add one unrelated record with a new documentation address; preserve answer.
- Relevant: remove a counted or extreme event, or modify the source/user/method evidenced by matching events; independently verify intended changed answer.
- Rename: consistently map all observable source addresses and auth usernames to fictional replacements; transform source/user answers, preserve others.
- Position: move timestamps of unrelated records earlier/later, retain every relevant event and timestamp, then sort chronologically. Reject if evidence positions do not change.

Variant generation is deterministic. The transformed answer must agree with the independently derived public query before execution. Rejection is recorded instead of forcing a case. The relevant IP/user modification and rename can overlap semantically; report family-specific rates and interpret this dependence cautiously.

## Metrics

All attempted exact-answer replies, including unparseable and endpoint failures, enter accuracy denominators. A run with fewer completed cases than planned is labeled incomplete/running. Comparison uses only observed parent/variant pairs; show counts and planned totals.

For n observed pairs, B is the count of correct parent predictions, T the count of correct variants and J the count with both correct.
- Baseline accuracy within paired group = B/n; transformed accuracy = T/n.
- Paired correctness = J/n.
- Correct invariance = both correct among answer-preserving pairs whose parent was correct, divided by number of answer-preserving pairs with a correct parent.
- Sensitivity = both correct among answer-changing pairs whose parent was correct, divided by number of answer-changing pairs with a correct parent.
- Accuracy degradation = (B - T)/n.
- Correct-to-incorrect transition rate = number of correct parents with noncorrect variants / B.
- Incorrect-to-correct transition rate = number of noncorrect parents with correct variants / (n - B).
- Undefined denominators are null.

Report unique baseline accuracy separately. Repeated variants and questions share four parent windows, so treating all pairs as independent observations would overstate certainty. Report descriptive paired counts and rates by family; no unqualified significance tests from this small sample.

## Evidence experiment

The prompt requests a typed final answer and original line numbers only. Gold evidence is canonical all matching lines for counts/source/entity questions and all tied extremal lines for first/last timestamps. Precision = unique valid gold references / total submitted references, including duplicates and out-of-range entries. Recall = unique matched gold references / gold count. F1 is the harmonic mean. Empty gold and empty prediction score 1 for both; a nonempty predicted set with empty gold scores zero. Exact evidence requires the entire gold set, no duplicates or invalid references. Joint correctness requires both correct answer and exact evidence. Correct answers with missing evidence are counted separately. Malformed evidence receives zero grounding scores; a well-typed answer within the expected object shape can still be scored independently. Macro-average over attempted cases including parse/endpoint failures.

Some source/entity questions could be justified by a subset of records; this experiment deliberately measures coverage of all canonical matching records, a stricter criterion than minimum proof. Tied timestamp records all count. Other valid alternative proofs are outside this canonical policy, and future template types need explicit evidence semantics.

## Parser versions and run identity

Original and counterfactual exact runs use original strict v1 answer grading. Parser v2 is a retrospective sensitivity analysis that accepts canonical ASCII decimal strings for counts and rejects duplicate JSON keys. It does not silently regrade historical runs. Evidence mode has its own prompt version and strict answer grading.

Every new measured run records dataset ID and seed, generator version, model digest, sampling parameters, prompt/grader version, software version, OS/Python/architecture, Ollama version where available, raw messages/replies, tokens, latency and status. A conservative input-byte-plus-overhead budget rejects oversized context before requesting inference. This estimate is a bound for short ASCII synthetic prompts with a small chat-template allowance, not a tokenizer measurement. Returned prompt counts and termination metadata provide additional evidence for auditing. Model inference can vary despite fixed generation seeds.
