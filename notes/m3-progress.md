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

`pytest tests/ -q`: **18 passed** (stages 1 to 11).

### Reflection (draft: rewrite in my own words before submission)

**Why must the node be safe to re-run?**
On resume, LangGraph runs the approval node again from its first line, and `interrupt()` returns the human's decision on the second pass. Anything above `interrupt()` runs twice: the print in my node shows this. If that code sent an email, wrote to a database, or registered the student, the action would happen twice, or happen before the human decided. So the node does nothing with side effects before `interrupt()`, and the write itself happens later, in the tools node, only after an approve or edit.

**Which of your tools need approval, and who decides that list?**
Only `register_course`, because it is the only tool that changes something outside the conversation. The read tools (`get_course`, `check_prerequisites`, `get_timetable`, `find_eligible_courses`, `calculate_gpa`, `search_policies`) cannot harm the student. The list `WRITE_TOOLS` is set in code by the developer, with the registrar's office deciding in a real deployment. The model never decides it: `route_after_agent` checks the tool name, not the model's opinion.

**What does the agent do after a rejection?**
The approval node answers every pending call with a `ToolMessage` "Rejected by advisor: <reason>" and sends the run back to the agent. The agent reads the reason and explains it to the student, and usually offers an alternative, for example checking prerequisites. Every tool call needs an answer before the model is called again, which is why each call gets its own rejection message. The experiment showed the agent repeats the reason to the student, so the advisor's reason must be clear and student-facing.

---
