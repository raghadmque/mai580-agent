# Stage 1
graph TD;
start([<p>start</p>]):::first
model(model)
end([<p>end</p>]):::last
start --> model;
model --> end;

## Stage 1 experiment results
 
| # | Question | Agent answer (short) | Correct? | Invented? |
|---|----------|----------------------|----------|-----------|
| 1 | What is a prerequisite course? | A class a student must complete before enrolling in a new course | Yes | No |
| 2 | How is GPA calculated on a 4.0 scale? | Multiply grade points by the credit hours of each course, then divide by total credit hours | Yes | No |
| 3 | What is the difference between dropping and withdrawing from a course? | Both mean leaving a class, with different effects on grades, transcripts, and fees | Yes | No |
| 4 | How many credit hours is a full-time load? | 12 to 15 credit hours per semester | Yes | No |
| 5 | What are the prerequisites of SE 444 at Alfaisal? | SE 443 (Software Engineering Project I) | No | Yes |
 
Correct answers: 4 of 5
 
Confident but invented: 1 of 5
 
## Stage 1 memory test
 
| Run | What I typed | What the agent answered | Remembered? |
|-----|--------------|-------------------------|-------------|
| 1 | My name is Raghad | Greeted me and replied normally | Not tested yet |
| 2 | What is my name? | I don't have access to your personal information, so I don't know your name. | No |
 
The agent forgets my name between two runs, because each run starts with a new, empty state. Stage 6 (short-term memory) fixes this.


Reflections:
1. Why does the node return {"messages": [reply]} and not the full message list?
The add_messages reducer adds the new reply to the end of the history for you. The node only needs to hand back the new part, so the node returns the reply alone. Returning the full list would add every message a second time and fill the history with copies.

2. What would happen if messages had no reducer?
Without a reducer, LangGraph replaces the old value with the new one. The node’s update would wipe out your question, and the state would hold the reply only. The agent would lose the conversation after every step.

3. Which of your five questions did the model get wrong, and why could it not know the answer? 
The model got question 5 wrong: “What are the prerequisites of SE 444 at Alfaisal?” The model learned only from public training data, and Alfaisal’s course catalogue is private, so the model never saw the real answer. Instead of saying “I don’t know,” the model invented a confident answer. 


## Stage 2 experiment

| # | Question | S1 quality | S1 seconds | S1 tokens | S2 quality | S2 seconds | S2 tokens |
|---|----------|------------|------------|-----------|------------|------------|-----------|
| 1 | What is a credit hour? | 5 | 2.0 | 138 | 5 | 3.5 | 576 |
| 2 | Can I take 21 credits? | 4 | 1.8 | 187 | 3 | 3.4 | 538 |
| 3 | How is GPA calculated? | 5 | 4.0 | 530 | 3 | 4.0 | 759 |
| 4 | What happens if I fail a course? | 4 | 2.4 | 276 | 5 | 4.3 | 916 |
| 5 | What are the prerequisites of SE 444 at Alfaisal? | 1 | 1.1 | 111 | 4 | 3.5 | 608 |
| 6 | Can I drop a course after week 6? | 4 | 1.3 | 143 | 4 | 3.2 | 587 |
| 7 | Can I withdraw from a course after week 6? | 4 | 1.6 | 164 | 4 | 3.1 | 502 |
| 8 | Can I take a course pass/fail? | 4 | 1.7 | 154 | 3 | 3.2 | 532 |
| 9 | How long does it take to graduate? | 4 | 1.2 | 145 | 3 | 3.1 | 436 |
| 10 | How many credits do I need to graduate? | 3 | 0.7 | 47 | 3 | 2.8 | 442 |
| | Total | 38 | 17.8 | 1895 | 37 | 34.1 | 5896 |

Stage 2 took about 1.9 times longer (34.1 vs 17.8 seconds) and used about 3.1 times more tokens (5896 vs 1895).


IS THE WORKFLOW WORTH 3 TIMES THE CALLS?

In my test, Stage 2 used about 3.1 times more tokens (5896 vs 1895) and took about 1.9 times longer (34.1 vs 17.8 seconds), while the total quality score stayed almost the same (37 vs 38). The workflow is worth the cost for risky questions about private facts, like the SE 444 prerequisites: Stage 1 invented “SE 443,” while Stage 2 said it could not verify the answer and pointed to the catalogue. For simple general questions, like “What is a credit hour?” or “How is GPA calculated?”, the workflow is not worth the cost, because Stage 1 already answered well and Stage 2 sometimes asked questions back instead of explaining.

REFLECTION 1: WHICH STATE FIELDS DOES REVIEW READ AND WRITE?

The review node reads one field, state[“draft”], which holds the first answer written by the generate node. Review does not read messages or analysis, so review sees only the draft and the rewrite instruction. Review writes one field, messages, by returning {“messages”: [AIMessage(final)]}. The add_messages reducer adds this final answer to the end of the conversation, so the student sees the reviewed answer and never sees the draft.

REFLECTION 2: ONE REQUEST WHERE THE FIXED PATH IS WRONG

A simple greeting like “Hi” or “Thanks” is a request where the fixed path is wrong. The agent still runs all 3 nodes: analyze restates the greeting and lists facts, generate writes a draft, and review rewrites the draft. This means 3 model calls and about 3 times the tokens for a reply that needs one short sentence. A better design sends greetings straight to a simple reply node, and Stage 3 (conditional routing) adds this kind of choice.


# Stage 3 graph diagram

---
config:
  flowchart:
    curve: linear
---
graph TD;
        __start__([<p>__start__</p>]):::first
        classify(classify)
        answer_policy(answer_policy)
        answer_course(answer_course)
        answer_gpa(answer_gpa)
        answer_general(answer_general)
        __end__([<p>__end__</p>]):::last
        __start__ --> classify;
        classify -. &nbsp;course_info&nbsp; .-> answer_course;
        classify -. &nbsp;other&nbsp; .-> answer_general;
        classify -. &nbsp;gpa&nbsp; .-> answer_gpa;
        classify -. &nbsp;policy&nbsp; .-> answer_policy;
        answer_course --> __end__;
        answer_general --> __end__;
        answer_gpa --> __end__;
        answer_policy --> __end__;
        classDef default fill:#f2f0ff,line-height:1.2
        classDef first fill-opacity:0
        classDef last fill:#bfb6fc


### Write 20 requests and label the correct intent yourself (eval/routing.jsonl).      
Accuracy: 20 of 20 = 100 %

Confusion table (rows = expected, columns = predicted)
| expected \ predicted | policy | course_info | gpa | planning | other |
|---|---|---|---|---|---|
| policy | 5 | 0 | 0 | 0 | 0 |
| course_info | 0 | 5 | 0 | 0 | 0 |
| gpa | 0 | 0 | 4 | 0 | 0 |
| planning | 0 | 0 | 0 | 3 | 0 |
| other | 0 | 0 | 0 | 0 | 3 |  


After changing to hard 

Accuracy: 20 of 20 = 100 %

Confusion table (rows = expected, columns = predicted)
| expected \ predicted | policy | course_info | gpa | planning | other |
|---|---|---|---|---|---|
| policy | 5 | 0 | 0 | 0 | 0 |
| course_info | 0 | 4 | 0 | 0 | 0 |
| gpa | 0 | 0 | 4 | 0 | 0 |
| planning | 0 | 0 | 0 | 4 | 0 |
| other | 0 | 0 | 0 | 0 | 3 |

almost the same 

### REFFLECTIONS:

REFLECTION 1: WHY IS A STRUCTURED-OUTPUT CLASSIFIER SAFER?

A structured-output classifier forces the model to fill in a form whose intent box only accepts one of 5 fixed labels: policy, course_info, gpa, planning, or other. If the model wrote the label as free text, it might reply “This looks like a GPA question!”, “GPA”, or “grade_calc”, and none of these match a key in the routing dictionary in add_conditional_edges. An unmatched key makes the graph crash or send the request down no branch at all. With structured output, the router always receives a valid label, so every request reaches an answer node. In my test, all 20 requests came back with a valid label, including the casual and the Arabic ones.

REFLECTION 2: WHICH REQUESTS BELONG TO TWO INTENTS, AND WHAT SHOULD THE ROUTER DO?

Some requests mix two intents. “If my GPA drops below 2.0, will I be dismissed?” mentions GPA but asks about a probation rule, so it sits between gpa and policy. “Can I retake SE 444 if I got a D?” names a specific course but asks about a retake rule, so it sits between course_info and policy. The router should pick the intent that matches what the student wants to do, not the words they use, so both examples go to policy. A better design adds a confidence score or a second label, and sends unclear requests to a node that asks the student a short clarifying question or answers both parts


# Stage 4 graph diagram
---
config:
  flowchart:
    curve: linear
---
graph TD;
        __start__([<p>__start__</p>]):::first
        classify(classify)
        answer_policy(answer_policy)
        answer_general(answer_general)
        agent(agent)
        tools(tools)
        final_answer(final_answer)
        __end__([<p>__end__</p>]):::last
        __start__ --> classify;
        agent -.-> __end__;
        agent -.-> tools;
        classify -. &nbsp;course_info&nbsp; .-> agent;
        classify -. &nbsp;other&nbsp; .-> answer_general;
        classify -. &nbsp;policy&nbsp; .-> answer_policy;
        tools --> final_answer;
        answer_general --> __end__;
        answer_policy --> __end__;
        final_answer --> __end__;
        classDef default fill:#f2f0ff,line-height:1.2
        classDef first fill-opacity:0
        classDef last fill:#bfb6fc

# Stage 4 experiment

| # | Question | Stage 1 answer | Stage 4 tool used | Stage 4 answer | Correct now? |
|---|----------|----------------|-------------------|----------------|--------------|
| 1 | What are the prerequisites of SE 444? | Asked which university; no answer | get_course | SE 301 and CS 220 | Yes |
| 2 | How many credits is AI 350? | Said it has no access to the catalogue; no answer | get_course | 3 credits | Yes |
| 3 | Which semester is SE 401 offered? | Asked which university; no answer | get_course | Fall | Yes |
| 4 | What is my GPA if I got A in 3 credits and B+ in 4 credits? | About 3.6, using B+ = 3.3 | calculate_gpa | 3.71, using B+ = 3.5 | Yes |
| 5 | I got B in 3 credits and C in 3 credits. What is my GPA? | 2.5 | calculate_gpa | 2.5 | Yes |
 
Correct with Stage 1: 1 of 5
 
Correct with Stage 4: 5 of 5
 
Correct answers from data/catalogue.json: SE 444 needs SE 301 and CS 220. AI 350 has 3 credits. SE 401 is offered in Fall. GPA for A (3) and B+ (4) is 3.71. GPA for B (3) and C (3) is 2.5.
 
In this run, Stage 1 did not invent course facts. It asked which university or said it had no catalogue, so it gave no usable answer. For question 4, Stage 1 used a different grade scale (B+ = 3.3) and got 3.6, while the tool uses B+ = 3.5 from the POINTS table and got 3.71. The tool is consistent, but its scale must match the university's official scale.
 
### Two-round request
 
Question: "Look up SE 444 and tell me if I can take it. I completed SE 301 and CS 102."
 
Tools called: get_course (SE 444) and check_prerequisites (SE 444, completed SE 301 and CS 102), both in the same round.
 
What went wrong: Nothing went wrong in this run. The model called both tools at once in one round, because check_prerequisites did not need the result of get_course: the student's completed courses were already in the question. The final answer was correct: the student is missing CS 220. The one-round limit only breaks a request where the second tool needs the first tool's result.

### REFFLECTIONS:

REFLECTION 1: REWRITE ONE TOOL DOCSTRING BADLY. DOES TOOL SELECTION CHANGE?

The model chooses a tool only from its name and docstring, so the docstring works like the label on a button. When I change the get_course docstring to “Does stuff.”, the model has less to go on and may skip the tool, pick the wrong tool, or answer from memory instead. Clear docstrings that say what the tool does and what to send in lead to correct tool calls.

To test: change the get_course docstring to “””Does stuff.”””, run python inspect_stage04.py, and check whether the TOOL CALLED line still shows get_course. Then put the good docstring back.

REFLECTION 2: WHY TEST TOOLS WITHOUT THE LLM?

The tools are normal Python functions, so their results are exact and repeatable: A in 3 credits and C in 3 credits always gives 3.0. Testing them without the model gives fast, free tests that check the code itself, not the model’s choices. If a later answer is wrong, these tests tell you whether the fault sits in the tool or in the model’s decision.

REFLECTION 3: WHAT DID THE TWO-ROUND REQUEST EXPOSE?

The graph allows only one round of tools: agent, then tools, then final_answer, with no way back to the agent. In my run, the SE 444 question still worked, because the model called both tools at once and neither needed the other’s result. A request where the second tool needs the first tool’s output, like checking each prerequisite of AI 350, fails, because the agent never sees the first result before deciding the next step. Stage 5 fixes this with a loop from tools back to the agent.