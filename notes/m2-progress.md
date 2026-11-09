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