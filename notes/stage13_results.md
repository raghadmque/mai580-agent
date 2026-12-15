# Stage 13 results

Mean ± standard deviation over 3 runs of the 47-case test set.

| Version | Correct (judge) | Route OK | Tools OK | Extra tool calls | Latency (s) | Cost ($) | Tokens |
|---|---|---|---|---|---|---|---|
| stage03 | 0.369 ± 0.012 | 0.901 ± 0.012 | 0.426 ± 0.000 | 0.000 ± 0.000 | 2.631 ± 0.069 | 0.00023 ± 0.00000 | 285 ± 2 |
| stage05 | 0.660 ± 0.000 | 0.922 ± 0.033 | 1.000 ± 0.000 | 0.128 ± 0.000 | 3.081 ± 0.120 | 0.00039 ± 0.00000 | 689 ± 3 |
| stage10 | 0.823 ± 0.012 | 0.766 ± 0.000 | 0.965 ± 0.012 | 0.496 ± 0.157 | 4.691 ± 0.112 | 0.00070 ± 0.00002 | 1379 ± 36 |
| stage10fix | 0.887 ± 0.025 | 0.766 ± 0.000 | 0.986 ± 0.012 | 0.376 ± 0.154 | 4.672 ± 0.049 | 0.00074 ± 0.00001 | 1522 ± 14 |

## Failure categories: stage10 (failed answers over 3 runs x 47 cases)

| Category | Failures |
|---|---|
| retrieval miss (policy answered without searching) | 10 |
| tool bug (calculate_gpa grade table differs from policy) | 6 |
| should have refused | 4 |
| judge error (answer correct, extra true fact marked wrong) | 3 |
| hallucination (D treated as a passed prerequisite) | 2 |

## Failure categories: stage10fix (failed answers over 3 runs x 47 cases)

| Category | Failures |
|---|---|
| tool bug (calculate_gpa grade table differs from policy) | 6 |
| judge error (answer correct, extra true fact marked wrong) | 3 |
| hallucination (D treated as a passed prerequisite) | 3 |
| should have refused | 3 |
| incomplete answer (dropped one tool result) | 1 |

## Judge agreement

I graded 20 answers by hand. The judge agreed with me on 19 of 20 (95%).
