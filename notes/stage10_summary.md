# Stage 10 results

| Version | Success (of 30) | Simple | Predictable | Complex | Avg tokens | Avg seconds | Avg cost per request (USD) |
|---|---|---|---|---|---|---|---|
| direct | 11 | 4/10 | 4/10 | 3/10 | 226 | 2.3 | $0.00033 |
| workflow | 29 | 10/10 | 9/10 | 10/10 | 1,365 | 3.9 | $0.00071 |
| agent | 29 | 10/10 | 9/10 | 10/10 | 1,289 | 3.0 | $0.00068 |
| hybrid | 28 | 10/10 | 9/10 | 9/10 | 1,851 | 5.8 | $0.00101 |

Router accuracy (hybrid): 29/30

| Request | True class | Routed to | Success |
|---|---|---|---|
| R16 | predictable | simple | PASS |
