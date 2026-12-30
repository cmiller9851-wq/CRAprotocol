# Supreme QPS review-priority adapter

`qps_priority.js` implements the candidate functional

```text
Q = (1 - D) * (α P + β G + γ R)
```

with the same domains as `QPS/Synthesis.lean` and `QPS/functional.py`.

Use `Q` only to rank review. Do not use it to certify truth, approve a Supreme mission, move funds, or assert ownership.

The live Supreme worker is `cmiller9851-wq/quickprompt-solutions/supreme/worker.js`. This directory holds the identical functional so the CRA protocol revision and the Supreme integration can be cross-checked. Production deployment requires owner approval.
