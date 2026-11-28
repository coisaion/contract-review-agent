# Authorized Real-Contract Evaluation Set

This directory defines the import contract for legally authorized, real,
redacted contracts. The repository does not contain customer contracts, and
the 201-case synthetic corpus must not be described as real contract data.

## Requirements

1. Record the internal authorization or data-processing agreement ID.
2. Confirm that evaluation use is permitted and that the data owner approved
   creating a redacted derivative.
3. Complete a second-person redaction review.
4. Remove names, email addresses, phone numbers, national IDs, bank cards, tax
   identifiers, addresses, signatures, and other direct or quasi-identifiers.
5. Keep the normalized dataset outside Git unless your security policy permits
   committing it. `real-redacted-approved.json` is ignored.

## Workflow

Copy `manifest.example.json`, replace the examples with authorized metadata and
local file paths, then run:

```powershell
cd backend
$env:PYTHONPATH = "."
..\.venv\Scripts\python.exe -m scripts.import_real_evaluation .\evaluation\real-redacted\manifest.json
..\.venv\Scripts\python.exe -m scripts.validate_real_evaluation .\evaluation\real-redacted-approved.json
```

Run it through the admin evaluation API by passing
`real-redacted-approved.json` as the dataset name.

## Metrics

The evaluator reports overall and per-contract-type:

- Field extraction accuracy.
- Clause/evidence localization accuracy.
- Risk precision, recall, F1, false-positive rate, and true negatives.
- Severity accuracy.
- Exact-case match rate.

Production acceptance should be based on a fixed, representative,
authorized real-contract set. A synthetic regression corpus remains useful for
deterministic CI checks but is not evidence of real-world generalization.
