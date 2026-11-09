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