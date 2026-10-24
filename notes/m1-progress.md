graph TD;
start([<p>start</p>]):::first
model(model)
end([<p>end</p>]):::last
start --> model;
model --> end;

Experiment results

#	Question	Agent answer (short)	Correct?	Invented?
1	What is a prerequisite course? | class that a student must complete successfully before enrolling in new course | yes | no 

2   How is GPA calculated on a 4.0 scale?| Grade Point Average multiplying those grade points by the number of credit hours for each course | yes | no

3	What is the difference between dropping and withdrawing from a course?| student decides to discontinue a class, and they often have different implications regarding grades, transcripts, and financial responsibilities | yes | no			

4	How many credit hours is a full-time load? | 12 to 15 credit hours per semester |	yes | no 		

5	What are the prerequisites of SE 444 at Alfaisal? typically requires the successful completion of **SE 443 (Software Engineering Project I)	| no | yes 

Correct answers: 4 of 5

Invented answers: 1 of 5

Asked My name is Raghad then Agent answered: I don't have access to your personal information, so I don't know your name. How can I assist you today
is not remembering me in the memory

Reflections:
1. Why does the node return {"messages": [reply]} and not the full message list?
The add_messages reducer adds the new reply to the end of the history for you. The node only needs to hand back the new part, so the node returns the reply alone. Returning the full list would add every message a second time and fill the history with copies.

2. What would happen if messages had no reducer?
Without a reducer, LangGraph replaces the old value with the new one. The node’s update would wipe out your question, and the state would hold the reply only. The agent would lose the conversation after every step.

3. Which of your five questions did the model get wrong, and why could it not know the answer? 
The model got question 5 wrong: “What are the prerequisites of SE 444 at Alfaisal?” The model learned only from public training data, and Alfaisal’s course catalogue is private, so the model never saw the real answer. Instead of saying “I don’t know,” the model invented a confident answer. 