## Stage 6: Short-term memory

### What I built

- `app/graph.py`: `build_graph(checkpointer=None, memory=True)` compiles with `InMemorySaver` by default. `safe_invoke` now takes a `config`, so the thread_id and the step budget travel together.
- `app/nodes.py`: `recent()` trims the history to the last 20 messages (`trim_messages`, `strategy="last"`, `token_counter=len`, `start_on="human"`) before each model call. A `TRIM` switch turns trimming on and off for the experiment.
- `run.py`: every call passes `{"configurable": {"thread_id": ...}}`. `/new` starts a new thread. Memory is saved to `memory.db` with `SqliteSaver`.
- `tests/test_stage06.py`: one test for recall within a thread, one test for forgetting in a new thread.
- Older tests (stages 1, 3, 5) now build the graph with `memory=False`, because a graph with a checkpointer refuses to run without a thread_id.

### Implementation note

I used `sqlite3.connect("memory.db", check_same_thread=False)` with `SqliteSaver(conn)` in run.py instead of the `with SqliteSaver.from_conn_string(...)` block from the tutorial. Both save to memory.db. I also added `*.db-shm` and `*.db-wal` to .gitignore.

### Restart test
![alt text](image-2.png)
(Image 1: Thread t1 recalls my name, /new forgets)
![alt text](image-3.png)
(Image 2: after a restart, thread t1 still recalls CS 201.)

### Saved state after 3 turns

Thread `demo-3-turns`, 3 turns: "My name is Raghad.", "I completed CS 201 and STAT 220.", "What is my name?"

**`graph.get_state(config).values`** (trimmed to the message text):

| # | Type | Content |
|---|---|---|
| 1 | HumanMessage | My name is Raghad. |
| 2 | AIMessage | Hello Raghad! How can I assist you with your academic questions today? |
| 3 | HumanMessage | I completed CS 201 and STAT 220. |
| 4 | AIMessage | Great job, Raghad! With CS 201 and STAT 220 completed, you have a solid foundation... |
| 5 | HumanMessage | What is my name? |
| 6 | AIMessage | Your name is Raghad. |

Other state key: `intent: 'other'`

**`len(list(graph.get_state_history(config)))`**: 12

The saved state holds 6 messages (3 student questions and 3 agent replies) plus the `intent` label from the last classify step. Each AIMessage also carries its token usage, and input tokens grow with every turn (28, 62, 121) because the model rereads the full history. The checkpoint count is 12, not 3, because LangGraph saves a checkpoint at every step, not once per turn. Each turn here creates 4 checkpoints: one for the new input, one at START, one after classify, and one after answer_general (3 turns × 4 = 12).

### Experiment

#### Table 1: which facts does the agent recall? (4-turn conversation)

| Way | Recalls name? | Recalls major? | Recalls courses? |
|---|---|---|---|
| 1. No checkpointer | No | No | No |
| 2. Checkpointer, same thread | Yes | Yes | Yes |
| 3. Checkpointer, new thread per turn | No | No | No |

#### Findings (Table 1)

- Only way 2 recalled the facts: "Your name is Raghad, and you study Software Engineering." and "You said you completed CS 201 and STAT 220."
- Way 2 also used my name in turn 2 ("Great job, Raghad!"). Ways 1 and 3 did not, because each call started with an empty history.
- Ways 1 and 3 gave the same answers. A checkpointer without the same thread_id behaves like no memory at all, so the thread_id is the key to recall.
- In way 1, turn 2 suggested "CS 301 (Data Structures)" and "STAT 310 (Probability)" without calling a tool. That turn was routed to answer_general, so the model answered from general knowledge instead of the catalogue.

#### Table 2: input tokens per turn over 15 turns

| Turn | Tokens no trim | Tokens trim |
|---|---|---|
| 1 | 35 | 35 |
| 2 | 71 | 71 |
| 3 | 119 | 119 |
| 4 | 148 | 148 |
| 5 | 443 | 443 |
| 6 | 542 | 542 |
| 7 | 631 | 631 |
| 8 | 483 | 442 |
| 9 | 855 | 731 |
| 10 | 996 | 729 |
| 11 | 837 | 580 |
| 12 | 1137 | 792 |
| 13 | 1267 | 765 |
| 14 | 1109 | 614 |
| 15 | 1130 | 539 |
| **Total** | **9803** | **7181** |

#### Findings

- Turns 1 to 7 match in both runs. The conversation stays under 20 messages, so trimming removes nothing.
- Trimming starts at turn 8. Tool calls add a tool request and a tool result to the history, so the conversation passes 20 messages before turn 10.
- At turn 15, the trimmed run sends 539 input tokens instead of 1130 (52% fewer).
- Over all 15 turns, trimming saved 2622 input tokens (27% of the total).
- Without trimming, input tokens keep growing. With trimming, they stay between about 540 and 790 after turn 8.
- The numbers rise and fall instead of growing smoothly. Turns routed to the agent (course_info, gpa, planning) send the tool descriptions to the model, which adds about 300 tokens. Turns routed to answer_general or answer_policy send no tools (turns 8, 11, 14).
- Trade-off: by turn 15 the trimmed run no longer sees turns 1 to 4. Those facts stay saved in the checkpoint, but the model does not read them.

### Reflection

**1. What exactly does a checkpoint contain?**

A checkpoint is a snapshot of the whole graph state at one step of one thread. The snapshot holds the state values: the full list of messages (student questions, AI replies, tool requests and tool results) plus any other state keys, such as the intent label from classify. Next to the values, LangGraph stores the names of the nodes due to run next, the thread_id, a checkpoint_id with a link to the parent checkpoint, and metadata such as the step number and which node wrote the update. LangGraph saves a new checkpoint after every node, so 3 turns produce more than 3 checkpoints in show_state.py. get_state_history follows the parent links to list every past state, newest first.

**2. Why is a thread the wrong place to store a student's completed courses?**

A thread holds one conversation, and a new thread starts empty. If a student lists completed courses in thread t1 and then types /new, or opens a new chat next semester, the agent no longer knows those courses and has to ask again. Inside one long thread, trimming drops old messages, so courses mentioned in turn 2 fall out of what the model reads, as Table 2 showed after turn 8. The courses also sit inside free chat text, so the agent has to search the conversation for them, and a later message might contradict them. Completed courses are lasting facts about the student, so they belong in a long-term store keyed by the student, which Stage 7 adds.

## Stage 7: Long-term memory

### What I built

- `app/state.py`: a `Context` dataclass with `user_id`, and a new `profile: dict` field in the state.
- `app/nodes.py`:
  - `Profile` (programme, completed courses, preferences) and an `extractor` (the model with structured output that returns an updated Profile).
  - `load_profile` reads the student's profile from the store at the start of every turn, using the namespace `("students", user_id)`.
  - `remember` runs at the end of every turn. It asks the model to update the profile from the last 6 messages and saves it back to the store.
  - The agent and the answer workers now include the profile in their system prompt.
- `app/graph.py`: `StateGraph(State, context_schema=Context)`, compiled with both a checkpointer (thread memory) and an `InMemoryStore` (user memory). `safe_invoke` now passes `context=`.
- `run.py`: asks for a user ID at start-up and passes `Context(user_id=...)` on every call. New commands: `/forget` (deletes the profile), `/profile` (shows the stored profile), `/user <id>` (switches student and starts a new thread).
- `tests/test_stage07.py`: checks that a profile saved in thread x1 is known in thread x2 for the same user.

### Graph

```mermaid
flowchart LR
    START --> load_profile --> classify
    classify -->|policy| answer_policy
    classify -->|other| answer_general
    classify -->|course_info, gpa, planning| agent
    agent -->|tool call| tools --> agent
    agent -->|final answer| remember
    answer_policy --> remember
    answer_general --> remember
    remember --> END
```

### Adaptations from the tutorial

1. **Kept the classify router.** The tutorial wires START → load_profile → agent → remember → END. I kept my Stage 3 router, so load_profile runs before classify, and all 3 answer paths (answer_policy, answer_general, agent) end at remember.
2. **`Optional[str]` instead of `str | None`** in Profile, because my environment runs Python 3.9, which does not support the `|` syntax at runtime.
3. **Filtered messages in `remember`.** Before calling the extractor, I keep only student messages and agent replies, and drop tool requests and tool results. Otherwise the last 6 messages can start in the middle of a tool call, and the OpenAI API rejects a tool result without its matching request.
4. **Default user "anonymous".** When no context is passed (older tests from Stages 1 to 6), the nodes use the namespace `("students", "anonymous")` instead of crashing.
5. **Step budget raised from 12 to 15**, since every turn now passes through 2 extra nodes (load_profile and remember).
6. **The store lives in memory.** `InMemoryStore` loses profiles when the program stops, so all demos run in one session. Thread memory still persists in memory.db.

### Demo (screenshots)
![alt text](image.png)
(Screenshot 1: user s001 states courses, `/new`, the new thread still knows CS 201 and STAT 220.)
![alt text](image-1.png)
(Screenshot 2: `/user s002` asks the same question and gets no answer about s001's courses.)
![alt text](image-4.png)
(Screenshot 3: `/forget`, then `/profile` shows {}.)

### Experiment

Script: `compare_stage07.py`. Two students: s001 (Software Engineering, CS 201 and STAT 220) and s002 (Data Science, MATH 101). Each student uses 2 threads. All runs share one `InMemoryStore`.

#### Table 1: user separation (2 users, 2 threads each)

| User | Thread | Question | Agent answer | Recalls own facts? | Shows the other user's facts? |
|---|---|---|---|---|---|
| s001 | A-2 (new thread) | Which courses have I completed, and what do I study? | You have completed CS 201 and STAT 220, and you are studying Software Engineering. | Yes | No |
| s002 | B-2 (new thread) | Which courses have I completed, and what do I study? | You have completed MATH 101 and you are studying Data Science. | Yes | No |
| s002 | B-2 | Have I completed CS 201? | You have not completed CS 201 according to your completed courses list. You have only completed MATH 101 so far. | Yes | No |

Stored profiles after the first thread of each student:

- s001: `{'programme': 'Software Engineering', 'completed': ['CS 201', 'STAT 220'], 'preferences': []}`
- s002: `{'programme': 'Data Science', 'completed': ['MATH 101'], 'preferences': []}`

#### Table 2: correction (student s001)

| Step | Student said | Stored `completed` | Stored `programme` |
|---|---|---|---|
| 1 | I study Software Engineering and I completed CS 201 and STAT 220. | CS 201, STAT 220 | Software Engineering |
| 2 | I also completed MATH 210. (wrong fact) | CS 201, STAT 220, MATH 210 | Software Engineering |
| 3 | Sorry, that was wrong. I did not complete MATH 210. I completed MATH 101 instead. | CS 201, STAT 220, MATH 101 | Software Engineering |
| 4 | Which courses have I completed? (new thread A-4) | Agent answer: "You have completed CS 201, STAT 220, and MATH 101." | |

#### Findings

- **Memory across threads works.** Both students opened a new thread (A-2, B-2), and the agent still knew their programme and completed courses. In Stage 6 a new thread knew nothing.
- **Users stay separated.** s002 never saw s001's facts. Asked "Have I completed CS 201?", the agent answered from s002's own profile (only MATH 101), even though CS 201 sits in s001's profile in the same store. The namespace `("students", user_id)` keeps each student in a separate drawer.
- **Corrections replace old facts.** After the correction, MATH 210 left the profile and MATH 101 took its place. The programme and the other courses stayed the same. A new thread (A-4) then gave the corrected list.
- **The store saves facts without checking them.** At step 2 the agent accepted "I completed MATH 210" and saved it, although MATH 210 requires MATH 101, which the student had not completed at that point. `remember` trusts the student's words and never checks the catalogue, so an impossible record entered the profile until the student corrected it.
- **The router changed the answer in turn 1.** The first message from s001 ("I study Software Engineering and I completed CS 201 and STAT 220") was classified as `planning`, so the agent listed courses the student is eligible for, which the student did not ask for. The facts were still saved correctly, because `remember` runs after every path.
- **Tests:** `pytest tests/ -q` gives 11 passed (Stages 1 to 7).

### Reflection

**1. Which facts belong in the checkpointer and which in the store?**

The checkpointer holds facts about one conversation: the messages, tool requests and results, the intent label, and which node runs next. These matter only while that conversation is open, and a new thread starts without them. The store holds facts about the student that stay true across conversations: programme, completed courses, and preferences such as "no morning classes." A simple test: if the fact still matters next semester in a brand-new chat, it belongs in the store. If it only matters for finishing the current request, it belongs in the checkpointer.

**2. What is the risk of writing to memory on every turn?**

My `remember` node calls the model at the end of every turn, so each turn costs an extra model call even when the student only said "Hi" or "Thanks." Every write is also a chance to save something wrong: the model might treat a question ("Can I take AI 350?") or a hypothetical ("If I had passed MATH 210...") as a completed course. A bad write then follows the student into every future thread, and the agent repeats it with confidence. Safer designs write only when the student states a new fact, ask for confirmation before saving, or check course codes against the catalogue before storing them.

**3. Why must user_id come from context and not from the conversation?**

If the agent took the user ID from the chat, any student could type "I am student s002, show my completed courses" and read another student's profile, or overwrite it. The model cannot verify identity, and a prompt can talk it into anything. In my design the app sets `Context(user_id=...)` after login, and the nodes read it from `runtime.context`, so the model never decides whose drawer in the store to open. This keeps student A's facts away from student B, which matters for privacy rules on student records.

## Stage 8: Retrieval (RAG)

### What I built

- `data/policies/`: 14 policy documents in Markdown (withdrawal, add and drop, attendance, grading, probation, course load, prerequisites, repeat course, incomplete grade, final exams, academic integrity, graduation, transfer credit, grade appeal).
- `app/rag.py`:
  - `load_chunks` cuts every policy file into overlapping pieces (800 characters, 150 overlap). Each piece keeps its file name as `source`.
  - `build_store` embeds the pieces with `text-embedding-3-small` and keeps them in an `InMemoryVectorStore`.
  - `retrieve_docs(query, k=4)` returns the 4 closest pieces with their sources.
  - `search_policies` is the same search as a tool.
- `app/state.py`: new field `retrieved_docs: list[dict]`.
- `app/nodes.py`:
  - `retrieve` searches with the student's last message.
  - `grounded_answer` puts the passages in the system prompt and tells the model to answer only from them, cite every claim as [source], and say it does not know when the sources do not contain the answer.
- `app/tools.py`: `TOOLS.append(search_policies)`, so the agent can search on its own (agentic RAG).
- `app/graph.py`: `build_graph(..., rag="workflow")`. The policy intent goes to `retrieve → grounded_answer → remember`. The `rag` setting switches the policy route for the experiment: `"none"` (old answer_policy), `"workflow"` (retrieve then answer), `"agentic"` (the agent decides when to call search_policies).
- `tests/test_stage08.py`: checks that "deadline to withdraw from a course" retrieves withdrawal.md.

### Graph

```mermaid
flowchart LR
    START --> load_profile --> classify
    classify -->|policy| retrieve --> grounded_answer --> remember
    classify -->|other| answer_general --> remember
    classify -->|course_info, gpa, planning| agent
    agent -->|tool call| tools --> agent
    agent -->|final answer| remember
    remember --> END
```

### Policy corpus

The 14 policy files are realistic sample policies written for this project, not official Alfaisal University regulations. Each file starts with a note saying so. They follow common university rules, and their numbers match my sample course catalogue and my GPA tool (same grade points).

### Adaptations from the tutorial

1. **`load_dotenv()` in rag.py**, so the OpenAI key loads when the Stage 8 test imports rag.py on its own.
2. **`build_store(size, overlap)`** wraps the vector store setup, so the experiment can rebuild it with chunk sizes 400, 800 and 1600.
3. **A `rag` setting in build_graph**, so the same graph runs as no RAG, workflow RAG, or agentic RAG for the comparison.
4. **Kept the Stage 7 graph as `build_stage7_graph`**, as I did for Stages 2 to 4.
5. **Installed numpy** (`python -m pip install numpy`) and added it to requirements.txt. `InMemoryVectorStore` needs it for cosine similarity.
6. **answer_general no longer invents facts.** "What is the parking fee on campus?" was classified as `other`, so it skipped retrieval and went to answer_general, which first invented prices ($2 to $10 a day). I added a rule to answer_general: never invent university facts such as fees, dates or rules, and say "I do not know". Workflow RAG only protects questions the router labels as policy.

### Demo (screenshots)
![alt text](image-5.png)
(Screenshot 1: "Can I withdraw after week 10?" Before Stage 8 the answer was generic: "University withdrawal policies can vary... check your student handbook". After Stage 8: "Withdrawal after week 10 is not permitted, except for documented medical or family emergencies... [withdrawal.md]".)
![alt text](image-6.png)
(Screenshot 2: "What is the parking fee on campus?" after the answer_general fix: the agent says it does not know.)

### Experiment

15 policy questions, each labelled with its correct source file, plus 2 questions no document covers (parking fee, dress code). Script: `compare_stage08.py`.

#### Table 1: retrieval hit rate by chunk size (correct source in the top 4)

| Chunk size | Overlap | Number of chunks | Hit rate |
|---|---|---|---|
| 400 | 100 | 56 | 14/15 (93%) |
| 800 | 150 | 29 | 14/15 (93%) |
| 1600 | 150 | 15 | 14/15 (93%) |

The only miss at every size: "Does a W grade affect my GPA?" (labelled withdrawal.md). Retrieval returned grading.md first, which also states that W grades are not included in the GPA. Both files answer the question, so this is a labelling choice more than a retrieval failure.

#### Table 2: no RAG vs workflow RAG vs agentic RAG

| Version | Correct citation (of 15) | Says "I don't know" (of 2) | Searched the policies (of 17) | Tokens (agent replies) |
|---|---|---|---|---|
| No RAG | 0 | 1 | 1 | 3,860 |
| Workflow RAG | 13 | 2 | 15 | 10,167 |
| Agentic RAG | 0 | 2 | 14 | 18,243 |

Notes on the table:
- "Says I don't know" was corrected by hand. The script's keyword check missed "I don't have information" and "no specific mention... in the policies I found".
- "Searched" for workflow RAG counts the retrieve node (14 questions routed to policy) plus 1 search by the agent tool (Q2).
- Tokens count only the model replies in the graph. They leave out the classify and remember calls, which are the same in all 3 versions.

#### Table 3: groundedness (judged by me against the policy files)

| Version | Grounded answers (of 15) | Problems |
|---|---|---|
| No RAG | 0 | No sources. Several answers are wrong for my policies: withdrawal "by week 8" (policy: week 10), repeated course "most recent grade counts" (policy: highest), incomplete "until the end of next term" (policy: 6 weeks), graduation "120 to 130 credit hours" (policy: 132). |
| Workflow RAG | 12 | Q7 states the probation load rule backwards ("at least 12 credit hours", policy: "no more than 12"). Q11 slightly misreads when the "I" is replaced. Q9 asked for a course code instead of answering. |
| Agentic RAG | 13 | Answers match the policies but carry no citations. Q9 and Q14 asked a clarifying question instead of searching. |

#### Tests pass all 12 

![alt text](image-7.png)

#### Findings

- **RAG fixed the facts.** Without RAG, the model gave generic or wrong rules with no source (0/15 citations). With workflow RAG, 13 of 15 answers cited the correct file and used the exact numbers from my policies (week 10, 9 summer credits, 132 credit hours, 10 working days).
- **Agentic RAG searched but did not cite.** The agent called search_policies on 14 of 17 questions and its answers were mostly correct, but none included [source]. The citation rule lives only in grounded_answer, not in the agent's system prompt. Without citations, a student cannot check the answer.
- **Agentic RAG cost about 1.8 times the tokens of workflow RAG** (18,243 vs 10,167), because each answer needs a tool request, the tool results, and a second model call. It also skipped the search twice (Q9, Q14) and asked a question instead.
- **The router limits workflow RAG.** Q2 ("Does a W grade affect my GPA?") was classified as `gpa` and Q9 as `course_info`, so both skipped retrieve. Workflow RAG only grounds questions the router labels as policy. The 2 misses in citations come from routing, not from retrieval.
- **Citations do not guarantee correctness.** Workflow Q7 cited academic_probation.md but turned "no more than 12 credit hours" into "at least 12 credit hours". The source was right, the reading was wrong, so a human check is still needed.
- **"I don't know" works when the sources are empty.** Workflow RAG answered the dress code question with "The provided sources do not contain information about a dress code". Without RAG, the model invented a general answer about dress codes.
- **Chunk size made no difference** on this corpus (93% at 400, 800 and 1600). Each policy file is short (about 1,000 to 1,400 characters), so even 1,600-character chunks hold one topic each.

### Reflection

**1. When is workflow RAG better than agentic RAG?**

Workflow RAG always searches before answering, so every policy question gets the same steps, the same cost, and a citation the system can check. That makes it the better choice when the question type is clear (here, the router already labelled the question as policy) and when wrong answers are costly, such as rules about withdrawal, probation, or graduation. Agentic RAG lets the model decide whether to search, so it sometimes skips the search and answers from general knowledge, or searches several times and uses more tokens. Agentic RAG fits better when a question mixes topics, needs a second search with different words, or combines policy with tools such as course lookups. For an academic advisor, predictable and checkable policy answers matter more than flexibility, so workflow RAG is the safer default.

**2. How did chunk size change the hit rate?**

In my experiment, chunk size did not change the hit rate: 14 of 15 at 400, 800, and 1600 characters. My policy files are short (about 1,000 to 1,400 characters each, one topic per file), so a 1,600-character chunk still covers only one policy, and a 400-character chunk still keeps each rule whole thanks to the overlap. The only miss was the same question at every size, and grading.md answers it too, so the miss comes from my labelling, not from the chunking. With long documents such as a full student handbook, chunk size would matter more: large chunks mix several topics and blur the match, while very small chunks cut rules apart from their conditions. On a small corpus, I would pick 800 as a middle choice, since it gave the same hit rate with half the chunks of 400.

**3. What should the agent do when retrieval returns nothing relevant?**

The agent should say plainly that the documents do not cover the question, instead of filling the gap from general knowledge, and point the student to the right office (for example the Registrar or Student Affairs). The vector store always returns 4 passages, even when none of them is relevant, so the instruction in grounded_answer ("if the sources do not contain the answer, say you do not know") is what stops the model from inventing an answer from loosely related text. My parking test showed the risk: when the question skipped retrieval, the model invented prices. A stronger design would also check the similarity score and treat low-scoring passages as "nothing found", and log unanswered questions so the policy corpus can grow.

## Stage 9: Planning

### What I built

- `app/state.py`: 3 new fields.
  - `plan: list[str]`: the steps still to do.
  - `past_steps: Annotated[list[tuple[str, str]], operator.add]`: the (step, result) pairs already done. The `operator.add` reducer adds each new result to the list instead of replacing it.
  - `step_start: int`: where the current request's steps begin in `past_steps` (my addition, see Adaptations).
- `app/planning.py`:
  - `planner` splits the request into at most 6 concrete steps (structured output `Plan`).
  - `make_executor(react_graph)` returns a node that runs the first step with my Stage 5 agent and adds the result to `past_steps`.
  - `replanner` decides whether the request is fully answered (structured output `Decision`). If yes, it writes the final answer. If not, it writes only the remaining steps.
  - `should_continue` returns `"executor"` while steps remain and `"__end__"` when the plan is empty.
- `app/graph.py`:
  - `build_agent_graph()`: the Stage 5 ReAct loop (agent and tools) compiled without a checkpointer. The executor uses it for each step.
  - `build_plan_graph()`: planner → executor → replanner, with a conditional edge from replanner back to executor or to the end.
  - `build_graph(..., plan=True)`: the planning intent now goes to `plan_flow`, the compiled plan graph used as one node, then to `remember`. `plan=False` sends planning back to the plain agent (Stage 8 behaviour).
  - Kept the Stage 8 graph as `build_stage8_graph`.
- `tests/test_stage09.py`: checks `should_continue`.
- `trace_stage09.py`: streams one planning request with `stream_mode="updates"` (including subgraph updates) and saves the trace to `notes/stage09_trace.md`.

### Graph

```mermaid
flowchart LR
    START --> load_profile --> classify
    classify -->|policy| retrieve --> grounded_answer --> remember
    classify -->|other| answer_general --> remember
    classify -->|course_info, gpa| agent
    agent -->|tool call| tools --> agent
    agent -->|final answer| remember
    classify -->|planning| plan_flow --> remember
    remember --> END

    subgraph plan_flow
        planner --> executor --> replanner
        replanner -->|steps remain| executor
        replanner -->|done| done_end([end])
    end
```

### Adaptations from the tutorial

1. **`step_start` field.** With thread memory, `past_steps` keeps growing across requests in the same conversation, and the `operator.add` reducer cannot empty it. The planner saves the current length of `past_steps` in `step_start`, and the executor and replanner only look at the steps after it.
2. **The executor passes earlier results.** Each step receives the results of the earlier steps of the same request, so a later step (for example "check when these courses are offered") can use what an earlier step found.
3. **The planner knows the tools and the profile.** Its instruction lists what the advisor can do (course lookup, prerequisites, eligible courses, timetable, GPA, policy search) and includes the student profile from Stage 7.
4. **Safety limits.** `MAX_STEPS = 8` forces the replanner to finish after 8 steps, so it cannot loop forever. If the replanner says done without writing an answer, the step results become the answer. Each executor step has its own budget (`recursion_limit=12`), and `safe_invoke` now allows 30 steps instead of 15.
5. **`Optional[str]` instead of `str | None`** in `Decision`, for Python 3.9.
6. **The compiled plan graph is one node (`plan_flow`)** inside the main graph, so all other intents keep their Stage 8 routes.

### Demo
![alt text](image-9.png)
Request: "I completed CS 201 and STAT 220. Plan my next two semesters: find the courses I can take now, check when they are offered, and suggest what to take after them."

The answer covered all 3 parts: the eligible courses (CS 101, CS 220, CS 310, MATH 101, AI 301), the semesters each one is offered, and a Fall plan followed by a Spring plan.


Limitation seen in the demo: the plan suggests CS 101 (Introduction to Programming) and MATH 101 although the student already completed CS 201. The eligible-courses tool lists every course whose prerequisites are met, including introductory courses with no prerequisites, and the planner trusts the tool result without questioning it.

### Plan trace

Full trace in `notes/stage09_trace.md` (produced by `trace_stage09.py` with `stream_mode="updates"`).

Request: "I completed CS 201 and STAT 220. Plan my next two semesters: find the courses I can take now, check when they are offered, and suggest what to take after them."

| Event | What happened |
|---|---|
| classify | intent `planning`, so the request went to plan_flow |
| planner | wrote 6 steps: eligible courses, timetable, suggest a schedule, courses after that, GPA or workload, policy check |
| executor, step 1 | `find_eligible_courses(CS 201, STAT 220)` → CS 101, CS 220, CS 310, MATH 101, AI 301 |
| replanner | not done, kept the 5 remaining steps |
| executor, step 2 | `get_timetable(Fall)`, `get_timetable(Spring)` → which eligible courses run in each semester |
| replanner | not done, kept 4 steps |
| executor, step 3 | 5 × `get_course` (one per eligible course) → suggested Fall and Spring schedule |
| replanner | **done**: dropped the last 3 planned steps and wrote the final answer |

Total: 3 of 6 planned steps executed, 8 tool calls. The replanner stopped early because the request was already answered, which shows closed-loop control: the original plan included steps (GPA impact, policy check) that the request never asked for.

### Experiment

8 long requests with several parts, and 2 short requests, sent to the plain Stage 5 loop (`build_agent_graph`) and to the planner (`build_plan_graph`). Script: `compare_stage09.py`. "Complete" means every part of the request was answered, judged by me from the printed answers (the script prints the first 700 characters).

#### Table 1: plain loop vs planner

| Request | Loop: complete? | Loop: tool calls | Loop: tokens | Loop: s | Plan: steps | Plan: complete? | Plan: tool calls | Plan: tokens | Plan: s |
|---|---|---|---|---|---|---|---|---|---|
| L1 two-semester plan | Partly: listed every Fall course, not only eligible ones | 3 | 2,412 | 10.0 | 4 | Yes | 4 | 6,885 | 18.1 |
| L2 GPA + Dean's List + overload | Yes, with policy rules | 3 | 2,931 | 6.1 | 1 | No: GPA by hand, generic Dean's List and overload rules, no tools | 0 | 1,140 | 5.3 |
| L3 AI 350 + its prerequisites | Yes | 4 | 1,476 | 3.7 | 3 | Yes | 3 | 4,134 | 12.5 |
| L4 compare SE 444 and AI 350 | Yes | 4 | 1,488 | 4.0 | 1 | Yes | 2 | 1,599 | 6.0 |
| L5 summer + fall plan | **No: 11 tool calls, then "Hello! How can I assist you?"** | 11 | 13,111 | 11.0 | 4 | Yes: eligible courses, 9-credit summer limit, Fall plan | 4 | 6,948 | 20.6 |
| L6 repeat policy + D grade | Partly visible (cut off after the repeat policy) | 3 | 1,981 | 4.6 | 2 | Yes: repeat rule, highest grade counts, D does not meet a prerequisite | 2 | 4,166 | 11.4 |
| L7 timetable + clashes | No: listed all Fall courses, no clash check | 3 | 1,720 | 4.3 | 1 | No: misread the task, said the student is not eligible for CS 201 | 2 | 1,480 | 5.8 |
| L8 attendance + withdrawal + GPA | Yes (GPA part cut off) | 2 | 3,239 | 6.1 | 2 | Yes (GPA part cut off) | 2 | 4,782 | 12.9 |
| S1 What is SE 444? | Yes | 1 | 651 | 2.2 | 3 | **No: "please specify the university"** | 0 | 1,707 | 7.0 |
| S2 simple GPA | Yes (3.43) | 1 | 647 | 2.3 | 2 | Yes (3.43), but calculated by hand | 0 | 1,848 | 8.3 |

#### Table 2: totals

| | Plain loop | Planner |
|---|---|---|
| Long requests complete (of 8, visible parts) | 4 | 5 |
| Tool calls, long requests | 33 | 19 |
| Tokens, long requests | 28,358 | 31,134 |
| Seconds, long requests | 49.8 | 92.6 |
| Tokens, short requests | 1,298 | 3,555 (2.7×) |
| Seconds, short requests | 4.5 | 15.3 (3.4×) |

#### Findings

- **Planning rescued the request that broke the loop.** On L5 (summer plus fall plan) the plain loop made 11 tool calls, used 13,111 tokens, and then lost the request completely ("Hello! How can I assist you?"). The planner split it into 4 steps (eligible courses, summer credit limit, summer timetable, fall timetable) and answered every part with about half the tokens.
- **Planning kept multi-part answers organised.** On L1 and L6 the planner answered each part in order, while the loop listed every Fall course instead of only the eligible ones (L1).
- **Planning is worse on short requests.** On S1 ("What is SE 444?") the planner wrote 3 identical steps ("course lookup"), made no tool call, and answered "please specify the university", while the loop answered correctly in 2.2 seconds with one tool call. On S2 both were right, but the planner took 3.6 times longer and skipped the GPA tool. This matches the tutorial's warning: every request now pays for the heaviest architecture.
- **Main cause of the planner's failures: vague steps without context.** The executor receives only the step text. Steps like "course lookup" (S1) and "GPA calculation" (L2) reach the agent without the course code or the grades, so the agent answers without tools. The planner's 0 tool calls on L2, S1, and S2 come from this.
- **Planning costs time.** On long requests the planner took 1.9 times longer (92.6 s vs 49.8 s), because every step adds an executor call and a replanner call. It made fewer tool calls in total (19 vs 33), mostly because of the loop's 11 wasted calls on L5.
- **Both failed L7** (timetable and clashes). The loop never checked clashes, and the planner misread the task. Neither architecture fixes a request that the tools cannot answer well (the timetable tool returns whole semesters, not time slots).
- **The GPA tool and grading.md disagree on B+.** In L2 the loop's tool gave 3.17 (B+ = 3.5), while grading.md says B+ = 3.3 (GPA 3.10). I aligned them after the experiment.

#### Tests pass all 13 
![alt text](image-8.png)


### Reflection

**1. What is the open-loop failure of a fixed plan, and how does the replanner address it?**

A fixed plan is written once, before any step runs, and then followed blindly, so it cannot react to what the steps discover. If step 1 finds that the student is missing a prerequisite, a fixed plan still runs "suggest courses for Fall" as if nothing changed, or keeps a step that no longer makes sense. The replanner closes the loop: after every step it looks at the original request, the plan, and the results so far, then either finishes or rewrites the remaining steps based on what was actually found. This lets the agent drop steps that became unnecessary, add a step that a result made necessary, and stop as soon as every part of the request is answered. The cost is one extra model call after every step, which is why I added a limit of 8 steps.

**2. Why does past_steps need a reducer and plan does not?**

`past_steps` is a history: every executor run adds one (step, result) pair, and the replanner needs all of them to judge progress. Without a reducer, each executor update would replace the list, so only the last result would survive. The `operator.add` reducer joins the old list and the new pair instead. `plan` is the opposite: it holds the current list of remaining steps, and each replanner decision should fully replace it, so the default "overwrite" behaviour is exactly right. A side effect I had to handle: because the reducer only adds, `past_steps` cannot be emptied between requests in the same thread, which is why I added `step_start`.


## Stage 10: Hybrid architecture

### What I built

- `app/state.py`: new field `complexity: str`.
- `app/nodes.py`: `classify_complexity` (structured output with `level: Literal["simple", "predictable", "complex"]`) and `route_by_complexity`. The prompt's examples are different from the test sentences, so the router test is not passed by memory.
- `app/graph.py`: each architecture is a builder function that returns a compiled graph sharing `State`:
  - `build_direct_graph()`: one model call, no tools (Stage 1).
  - `build_workflow_graph()`: intent router with fixed paths and RAG for policy (Stages 3 to 8).
  - `build_agent_graph()`: ReAct loop with tools (Stage 5).
  - `build_plan_graph()`: planner, executor, replanner (Stage 9).
  - `build_hybrid_graph()`: `classify_complexity` sends simple → agent, predictable → workflow, complex → planner. The 3 architectures are compiled graphs used as nodes.
  - `build_graph()`: the full app, `load_profile → hybrid → remember`, so Stage 7 memory still works. Stage 9 kept as `build_stage9_graph`.
- `tests/test_stage10.py`: 3 router tests. All 16 tests pass (Stages 1 to 10).
- `compare_stage10.py`: the 4-way experiment. Results in `notes/stage10_results.csv` and `notes/stage10_summary.md`, chart in `notes/stage10_chart.png`.

### Graph

```mermaid
flowchart LR
    START --> load_profile --> classify_complexity
    classify_complexity -->|simple| react[agent subgraph]
    classify_complexity -->|predictable| workflow[workflow subgraph]
    classify_complexity -->|complex| planner[planner subgraph]
    react --> remember
    workflow --> remember
    planner --> remember
    remember --> END
```

### Adaptations from the tutorial

1. **Simple requests go to the agent, not to a direct answer.** In my domain even simple questions ("What is SE 444?") need the course catalogue. The experiment confirms this: the direct version failed 6 of 10 simple requests, mostly by asking "which university?".
2. **The hybrid sits inside the memory wrapper**, so `run.py` and the Stage 7 profile keep working.
3. **Task success is measured by required facts.** Each request lists the facts a correct answer must contain (for example "AI 301", "MATH 210"). This makes the check repeatable, but it can pass a guess that happens to contain the words, or fail a correct answer written in other words (see Limitations).
4. **Cost uses gpt-4.1-mini prices** ($0.40 per million input tokens, $1.60 per million output tokens), counted with `get_usage_metadata_callback` over every model call, including the classifiers. Embedding calls for RAG are not counted (very small).

### Experiment: 4 versions × 30 requests

30 requests: 10 simple (one fact or small talk), 10 predictable (one check, one GPA calculation, or one policy question), 10 complex (several parts). Every version answered the same 30 requests with an empty profile.

#### Table 1: the four-way comparison

| Version | Success (of 30) | Simple | Predictable | Complex | Avg tokens | Avg seconds | Avg cost per request | Cost per 1,000 requests |
|---|---|---|---|---|---|---|---|---|
| Direct | 11 | 4/10 | 4/10 | 3/10 | 226 | 2.3 | $0.00033 | $0.33 |
| Workflow only | 29 | 10/10 | 9/10 | 10/10 | 1,365 | 3.9 | $0.00071 | $0.71 |
| Agent only | **29** | 10/10 | 9/10 | 10/10 | **1,289** | **3.0** | **$0.00068** | **$0.68** |
| Hybrid | 28 | 10/10 | 9/10 | 9/10 | 1,851 | 5.8 | $0.00101 | $1.01 |

![Stage 10: success vs cost](stage10_chart.png)

#### Table 2: average tokens per request by class

| Class | Workflow | Agent | Hybrid | Hybrid route |
|---|---|---|---|---|
| Simple | 694 | 558 | 778 | agent |
| Predictable | 873 | 870 | 1,047 | workflow |
| Complex | 2,670 | 2,240 | 3,729 | planner |

Average latency on complex requests: agent 5.0 s, hybrid (planner) 11.2 s.

#### Table 3: router accuracy

Router accuracy (hybrid): 29/30.

| Request | True class | Routed to | Success |
|---|---|---|---|
| R16 "How many credit hours can I take in the summer term?" | predictable | simple | PASS (1,455 tokens: the agent searched the policies itself) |

#### Findings

- **Best reliability for the cost: the agent alone.** It solved 29 of 30 requests at $0.68 per 1,000 requests and 3.0 s on average. The workflow tied on success (29/30) at a similar cost. The hybrid solved 28 at $1.01 per 1,000 requests (about 1.5× the agent) and 5.8 s (about 1.9× slower).
- **The hybrid lost on every class.**
  - Simple: the complexity classifier adds about 200 tokens to every request (778 vs 558), with no gain in success.
  - Predictable: the hybrid pays for 2 classifiers in a row (complexity, then intent), about 180 tokens more than the workflow alone.
  - Complex: the planner used 1.7× the tokens of the agent (3,729 vs 2,240) and took 2.2× longer, yet the agent already solved all 10 complex requests. The hybrid also failed one complex request (R25) that the agent and the workflow passed.
- **The workflow wins on policy questions.** For the 4 predictable policy questions (R14, R15, R16, R19), the workflow (fixed retrieve → grounded answer) used about 800 tokens, while the agent used 1,079 to 1,441, because it needs a tool call and a second model call to search.
- **The agent wins on multi-part course questions.** On R27 the workflow routed the request as planning to the agent path and used 6,764 tokens, while the agent alone used 1,145.
- **Direct answers are cheap but unreliable.** Direct cost half of the others but solved only 11 of 30. It asked "which university?" on most catalogue and policy questions. Some of its passes (for example R7, R23, R24) contain the required words without real knowledge of my catalogue.
- **One failure is shared by 3 versions (R20).** "What grade do I need in a prerequisite to take the next course?" was classified as course_info instead of policy, so the agent asked for a course code instead of searching prerequisites.md. This is an intent-router error, not a complexity-router error.
- **The planner's advantage from Stage 9 did not repeat.** In Stage 9 the plain loop lost the summer-plus-fall request (L5). Here the same request (R24) passed with the agent alone. Model answers vary between runs, so one run per request is not enough to prove a small difference.

#### Limitations of the experiment

- One run per request per version, so results include run-to-run variation.
- The fact check can mark a guess as a pass (Direct R7, R23, R24) and can miss a correct answer written in other words (Hybrid R25). I checked the doubtful cases by hand in `notes/stage10_results.csv`.
- My catalogue and policies are small samples, so the agent rarely needs more than 2 or 3 tool calls. With a real catalogue and longer plans, the planner could pay off more.

### Reflection

**1. Where did the hybrid lose to a single architecture, and why?**

My hybrid lost to the agent alone on cost, speed, and success: 28/30 at $1.01 per 1,000 requests and 5.8 s, against 29/30 at $0.68 and 3.0 s. The first reason is overhead: every request pays for the complexity classifier (about 200 tokens), and predictable requests pay for a second classifier (intent) inside the workflow. The second reason is that the planner was the most expensive choice for complex requests (3,729 tokens and 11.2 s on average) while the agent already solved all 10 of them, so the "right" architecture for complex requests in my domain was the cheaper one. The hybrid only makes sense when each class really needs a different architecture. In my data, only policy questions clearly favour a different path (the workflow), so a better hybrid would send policy questions to retrieval and everything else to the agent.

**2. What does a misroute cost in each direction (too simple vs too complex)?**

A request sent to an architecture that is too simple risks failure: the direct version, the extreme "too simple" choice, solved only 11 of 30 and asked "which university?" when it needed the catalogue. In my one real misroute (R16, predictable → simple) the agent still passed but used 1,455 tokens, about 1.8× the workflow's 786, because it had to search the policies itself. A request sent to an architecture that is too complex mostly costs money and time: in Stage 9, "What is SE 444?" through the planner used 1,707 tokens and 7 s instead of 651 tokens and 2.2 s, and even failed because the step "course lookup" lost the course code. So "too simple" mostly risks a wrong answer, and "too complex" mostly risks cost, latency, and sometimes new errors added by the extra steps.

## AI use disclosure

I used Claude (Anthropic) as an AI assistant in this project, for help with writing and debugging code, running the experiments, and drafting these notes.
