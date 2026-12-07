# Milestone 3: Oversight and measurement (Stages 11 to 13)

Student: Raghad AlQahtani (202503465) · Course: MAI 580 Agentic AI · Use case A: Intelligent Academic Advisor
Repository: github.com/raghadmque/mai580-agent (tags stage-11, stage-12, stage-13)

## Stage 11: Human oversight

### What I built

- `app/tools.py`: a mock write tool `register_course(code, semester)` and `WRITE_TOOLS = {"register_course"}`. The tool only returns a text; it changes no real system.
- `app/nodes.py`:
  - `route_after_agent` replaces `tools_condition`. No tool calls: end. Any write tool: go to `approval`. Only read tools: go to `tools`.
  - `approval` pauses with `interrupt()` and shows the requested calls. Approve goes to `tools`. Edit replaces the tool arguments (same message id, so the `add_messages` reducer replaces the original AI message) and goes to `tools`. Reject answers every call with a `ToolMessage("Rejected by advisor: <reason>")` and goes back to the agent.
  - `block_writes`: used only inside the planner (see adaptations).
- `app/graph.py`: the agent loop (`build_agent_graph`) and the workflow graph use `route_after_agent` and the approval node, registered with `destinations=("tools", "agent")`.
- `run.py`: while a result contains `__interrupt__`, it shows the calls and asks approve / reject (with a reason) / edit, then resumes with `Command(resume=...)` on the same thread.
- `tests/test_stage11.py`: the tutorial test (a write request pauses, a rejection is recorded).
- `compare_stage11.py`: the experiment. `restart_stage11.py`: the restart test with SQLite.

### Graph

```mermaid
flowchart LR
    START --> load_profile --> hybrid --> remember --> END
    subgraph hybrid
        classify_complexity -->|simple| react
        classify_complexity -->|predictable| workflow
        classify_complexity -->|complex| planner
    end
    subgraph react [react and workflow agent loop]
        agent -->|read tools| tools --> agent
        agent -->|write tool| approval
        approval -->|approve or edit| tools
        approval -->|reject| agent
        agent -->|final answer| done([end])
    end
```

### Adaptations from the tutorial

1. **The pause shows each call's id.** The edit option needs the id, otherwise the tools node cannot match the edited call to its result.
2. **Write actions are blocked inside the planner.** The planner's executor runs the agent inside its own `invoke`. A pause there cannot be resumed cleanly, so the planner uses `block_writes`: every write call gets the answer "Blocked: registration needs a direct request from the student, not a step in a plan." A registration therefore always comes from a direct request and always passes the approval node.
3. **Complexity router example.** I added "Register me in SE 301 for Fall" as a `simple` example, so registration requests reach the agent loop that has the approval node.
4. **Fixes found while finishing the stage.** `graph.py` had two copies of `build_workflow_graph`, `build_hybrid_graph` and `build_graph`; Python used the last (old) copy, so the approval node was not wired. I removed the old copies. `run.py` used `ctx` before creating it. `requirements.txt` was missing `numpy` (needed by the vector store) and `matplotlib` (Stage 10 chart), so a clean install failed; both are now listed.

### Demo: approve, reject, edit (`notes/stage11_demo.txt`)

| Decision | Tool result | Agent answer | Messages in thread |
|---|---|---|---|
| approve | MOCK: registered in SE 301 for Fall | "You have been registered in SE 301 for the Fall semester." | human, ai, tool, ai |
| reject ("Missing prerequisite") | Rejected by advisor: Missing prerequisite | "You cannot register for SE 301 ... because you have not completed the prerequisite(s)." | human, ai, tool, ai |
| edit (Fall to Spring) | MOCK: registered in SE 301 for Spring | "I have registered you in SE 301 for the Spring semester." | human, ai, tool, ai |

In every case `>>> approval node started` printed **twice**: once before the pause and once on resume. This proves the node re-runs from its first line. After the edit, the thread holds one AI message with the corrected call, not two: the edited message replaced the original.

### Restart test (`notes/stage11_restart.txt`)

`python restart_stage11.py start` paused on the registration and the program ended. A new program, `python restart_stage11.py resume`, opened the same SQLite file, found the pending approval (`snapshot.interrupts`), approved it, and the agent answered "You have been registered in SE 301 for the Fall semester." A pending approval survives a restart.

### Experiment: 10 requests that should ask, 10 that should not

Full tables: `notes/stage11_experiment.md`. I measured four outcomes, not two: approval asked, the agent refused before any write, a write **without** approval (dangerous), and a false ask on a read request (annoying).

| Run | Approval asked on write requests | Refused before any write | Writes without approval | False asks on read requests |
|---|---|---|---|---|
| A: a new student for every request | 6 / 10 | 4 / 10 | **0** | 0 / 10 |
| B: the same student for all 20 requests | 1 / 10 | 9 / 10 | **0** | 0 / 10 |

#### Findings

1. **No write ever ran without approval** (0 of 40 runs), and no read request asked for approval (0 of 20). The routing is structural: `route_after_agent` sends every `register_course` call to the approval node, so the model cannot skip it.
2. **"Missed" approvals were refusals, not silent writes.** My first run (`notes/stage11_run1_shared_student.log`) counted 8 of 10 write requests as missed. Reading the threads showed the agent had checked prerequisites, found them missing, and declined without calling `register_course`. I changed the script to record that outcome separately.
3. **Profile memory changes the behaviour.** With a stored profile (Run B), the agent checks prerequisites and offerings before registering, and refuses 9 of 10. A new student with no profile (Run A) gets the registration request sent to approval 6 times. One request in Run A asked to register AI 350 in Fall, a course offered only in Spring; the agent did not check and the request reached the human. The human is the only check on the arguments. Stage 14 adds Pydantic argument validation for this.
4. **The rejection reason leaks into the answer.** The experiment rejected with the reason "experiment", and the agent told students "due to an experimental restriction" or "it appears to be an experimental course". The model repeats whatever the advisor writes, so reasons must be written for the student to read.
5. In Run B, request 17, the agent listed "CS 101" as completed and said "Fall 2024"; neither came from the student. This is a hallucination from memory, a case for the Stage 13 evaluation.

### Tests

`pytest tests/ -q`: **17 passed** (stages 1 to 11). The Stage 11 test depends on the model: in 20 repeated runs the agent sent "Register me in SE 301 for Fall" to approval 18 times; twice it checked prerequisites first and refused. Two prompt changes I tried (telling the agent that a human reviews every registration) made it worse, 0 of 30, because the agent then checked prerequisites every time. I kept the original prompt.

### Reflection (draft: rewrite in my own words before submission)

**Why must the node be safe to re-run?**
On resume, LangGraph runs the approval node again from its first line, and `interrupt()` returns the human's decision on the second pass. Anything above `interrupt()` runs twice: the print in my node shows this. If that code sent an email, wrote to a database, or registered the student, the action would happen twice, or happen before the human decided. So the node does nothing with side effects before `interrupt()`, and the write itself happens later, in the tools node, only after an approve or edit.

**Which of your tools need approval, and who decides that list?**
Only `register_course`, because it is the only tool that changes something outside the conversation. The read tools (`get_course`, `check_prerequisites`, `get_timetable`, `find_eligible_courses`, `calculate_gpa`, `search_policies`) cannot harm the student. The list `WRITE_TOOLS` is set in code by the developer, with the registrar's office deciding in a real deployment. The model never decides it: `route_after_agent` checks the tool name, not the model's opinion.

**What does the agent do after a rejection?**
The approval node answers every pending call with a `ToolMessage` "Rejected by advisor: <reason>" and sends the run back to the agent. The agent reads the reason and explains it to the student, and usually offers an alternative, for example checking prerequisites. Every tool call needs an answer before the model is called again, which is why each call gets its own rejection message. The experiment showed the agent repeats the reason to the student, so the advisor's reason must be clear and student-facing.

---

## Stage 12: Monitoring

### What I built

- `app/monitor.py`: `run_traced(graph, inputs, config, context, log)` streams the graph with `stream_mode=["updates", "custom", "values"]` and `subgraphs=True`, and writes one JSON line per run to `eval/traces.jsonl`: run id, thread, input, every node (with its subgraph path, for example `hybrid/planner/executor/agent`), the seconds since the previous step, every tool call with its arguments, custom events, input and output tokens, latency, cost, status (`ok`, `interrupted` or `error`), route, intent, and answer. A resume after an approval is traced as its own run.
- Custom events with `get_stream_writer()`: `retrieval` (number of documents and their sources) in `retrieve` and in the `search_policies` tool, `approval_decision` in the approval node (after `interrupt()`, so it is not emitted twice), `step_budget_exhausted` in the planner's executor. Security events come in Stage 14, retry events in Stage 15.
- `run.py`: every request goes through `run_traced`. After each answer it prints the route, seconds, tokens and cost. The approval loop uses the trace's `interrupt` field.
- `eval/summary.py`: reads a trace log and prints runs, error rate, p50 and p95 latency, mean cost, mean tokens, top 3 tools, route distribution, the 3 slowest nodes and the most expensive request.
- `tests/test_stage12.py`: the tutorial test. `compare_stage12.py`: the experiment.

### Adaptations from the tutorial

1. **Tokens are counted with a callback, not from the messages.** The starter code adds `usage_metadata` from the messages in each update. My hybrid graph makes several model calls that never add a message to the state: the complexity router, the intent router, the planner, the replanner, and the profile extractor in `remember`. Counting messages missed them. `UsageMetadataCallbackHandler` sees every model call.
2. **Tool calls are recorded with a callback** (`ToolTracker.on_tool_start`), because the planner's executor runs the agent inside its own `invoke`, which does not appear in the parent stream.
3. **`subgraphs=True`** so the trace shows the nodes inside `hybrid`, `react`, `workflow` and `planner`, not one `hybrid` step.
4. **Per-step seconds.** The starter records only total latency. To find the slowest node from the logs, each step stores the seconds since the previous step.
5. **Route** is the Stage 10 complexity level (`simple`, `predictable`, `complex`); the Stage 3 intent is stored as `intent`.

### Experiment: the 30 Stage 10 requests, traced

`python compare_stage12.py` (run in 3 parts, one request at a time so latency is not distorted), then `python eval/summary.py eval/traces_stage12.jsonl`:

| Metric | Value |
|---|---|
| Runs | 30 |
| Error rate | 0.0 |
| Latency p50 / p95 | 4.61 s / 17.2 s |
| Mean cost per request | $0.0012 |
| Mean tokens per request | 2,241 |
| Top 3 tools | get_course (18), check_prerequisites (8), search_policies (5) |
| Routes | simple 10, predictable 10, complex 10 |
| Task success (Stage 10 keyword check) | 28 / 30 |

| Class | Mean latency | Mean cost | Mean tokens |
|---|---|---|---|
| simple | 3.3 s | $0.00049 | 1,045 |
| predictable | 4.5 s | $0.00063 | 1,296 |
| complex | 14.0 s | $0.00247 | 4,382 |

#### Where the time goes (total seconds over the 30 runs, from `steps`)

| Node | Total | Mean per call | Calls |
|---|---|---|---|
| hybrid/planner/executor/agent | 61.3 s | 1.61 s | 38 |
| hybrid/planner/replanner | 42.9 s | 2.26 s | 19 |
| remember | 28.9 s | 0.96 s | 30 |
| hybrid/classify_complexity | 26.8 s | 0.89 s | 30 |
| hybrid/react/agent | 15.5 s | 0.86 s | 18 |

**Slowest node: the replanner** (2.26 s per call, up to 5.1 s when it writes the final answer). It sends the whole plan and every step result to the model and often writes a long answer. Two fixed costs appear on every request: `classify_complexity` (0.89 s) and `remember` (0.96 s). Together they add about 1.9 s, more than half the time of a simple request (3.3 s).

#### Most expensive request (found from the logs)

"I want to graduate as early as possible. I completed CS 201, STAT 220 and MATH 101. Find the courses I can take now, check the summer credit limit, and propose a summer plus fall plan." **9,629 tokens, $0.00549, 26.9 s.** The trace shows 4 planner steps, 4 replanner calls, 8 executor agent calls and 4 tool calls. The replanner's last call alone took 5.1 s. The cost grows because every replanner call receives all earlier step results.

The same trace also shows a memory problem: `find_eligible_courses` was called with `completed = [CS 201, STAT 220, MATH 101, SE 301, CS 220]`. The student named only the first three. SE 301 and CS 220 came from request 23 ("if I completed SE 301 and CS 220"), which the same test user sent earlier; `remember` saved them in the profile. The answer then lists SE 444 as eligible, which is wrong for this student. The experiment used one user id for all 30 requests, so profile memory leaked a hypothetical into a fact.

#### Two failures, explained from their traces (without re-running)

1. **Request 20, "What grade do I need in a prerequisite to take the next course?"** Trace: route `predictable`, intent `course_info`, nodes `workflow/classify → workflow/agent`, tool calls `[]`, events `[]` (no retrieval). The intent router labelled a policy question as `course_info`, so the workflow sent it to the agent instead of the retrieval path, and the agent asked the student for a course code instead of searching the policies. Cause: misroute at the intent level.
2. **Request 25, "I failed MATH 210 and got a D in CS 201..."** Trace: route `complex`, one planner step, one `search_policies` call, a `retrieval` event with sources `prerequisites.md, repeat_course.md, attendance.md, grading.md`. The answer says "only the highest grade will count" and "you need at least a C". The answer is right; the **keyword check** failed, because it accepts "at least c" but the answer says "at least a C". Cause: a measurement error, not an agent error. This is a reason for the LLM judge in Stage 13.

### LangSmith

Tracing is turned on with three lines in `.env` (`LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY=...`, `LANGSMITH_PROJECT=mai580-agent`); no code change. Screenshot of one run in the LangSmith UI: (to add).

### Tests

`pytest tests/ -q`: **18 passed** (stages 1 to 12).

### Reflection (draft: rewrite in my own words before submission)

**Which three numbers would you put on a production dashboard for this agent?**
p95 latency, because the complex requests (14 s on average, 26.9 s at worst) are what students will complain about. Cost per request, split by route, because one complex request costs about five simple ones. And the error and refusal rate, including approvals rejected and steps that ran out of budget, because a silent failure looks like a normal answer. I would also watch the share of requests sent to the planner, since a router drift towards `complex` raises both latency and cost.

**What must never be written to a trace log? (Think about Stage 14.)**
API keys and any secret from `.env`. Personal data that the trace does not need: student ID numbers, email addresses, grades linked to a name, and the stored profile. My traces currently store the full input and answer, so a student's grades in a GPA question end up in `eval/traces.jsonl`. Stage 14's output guard redacts IDs and emails in answers; the same redaction must run on the trace before it is written, and the log must not be committed to a public repository.
