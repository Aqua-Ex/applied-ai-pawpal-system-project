# PawPal+ — Final AI Project

System Diagram

```mermaid
flowchart TD
    Human([" Owner / User"])
    HumanCheck([" Human Review\nHistory Tab"])
    Grader([" Grader / Tester\npytest + eval suite"])

    subgraph Input["Input Layer"]
        PetForm["Pet & Task Setup\nname · species · tasks · availability"]
        ChatIn["Chat Question\nfree-text input"]
        AgentBtn["Run Care Agent\nbutton click"]
    end

    subgraph Core["Core OOP — pawpal_system.py"]
        PetObj["Pet + Task Objects\ndata model"]
        Scheduler["Scheduler\ngreedy algorithm\ntime-of-day heuristic"]
    end

    subgraph AILayer["AI Layer"]
        Retriever["Retriever\nai/rag.py\nTF-IDF over\nknowledge_base/"]
        Agent["Agent\nai/agent.py\nGemini gemini-2.5-flash\ntool loop + self-verify"]
        Guardrails["Guardrails\nai/guardrails.py\ndisclaimer · validation · logging"]
    end

    subgraph Output["Output Layer"]
        Schedule["Daily Schedule\nUI cards + table"]
        ChatOut["Chat Response\nRAG-grounded answer"]
        CarePlan["Care Plan\n+ verification badge\n+ reasoning steps"]
        LogFile["ai_log.jsonl\nevery AI call recorded"]
    end

    subgraph Testing["Reliability & Testing"]
        UnitTests["Unit Tests\ntest_pawpal.py\n20 test cases"]
        EvalSuite["Eval Suite\n4 canned prompts\nkeyword pass/fail"]
    end

    %% User inputs
    Human -->|"fills form"| PetForm
    Human -->|"types question"| ChatIn
    Human -->|"clicks button"| AgentBtn

    %% Core OOP
    PetForm --> PetObj
    PetObj --> Scheduler
    Scheduler --> Schedule

    %% Chat flow
    ChatIn --> Retriever
    Retriever -->|"top-3 knowledge chunks"| Agent
    PetObj -->|"pet context"| Agent
    Agent -->|"Gemini API call"| Agent
    Agent --> Guardrails
    Guardrails -->|"inject disclaimer\nif medical keywords"| ChatOut

    %% Agent flow
    AgentBtn --> Agent
    Agent -->|"tool: get_pet_info\nget_overdue_tasks"| PetObj
    PetObj -->|"serialized data"| Agent
    Agent -->|"self-verify call\nplan vs knowledge base"| Agent
    Agent --> Guardrails
    Guardrails --> CarePlan

    %% Logging
    Guardrails -->|"log every call"| LogFile
    LogFile --> HumanCheck

    %% Testing
    UnitTests -->|"tests"| Core
    EvalSuite -->|"4 test prompts"| Agent
    EvalSuite --> Grader
    UnitTests --> Grader

    %% Styles
    classDef human fill:#ede9fe,stroke:#7c3aed
    classDef input fill:#dbeafe,stroke:#2563eb
    classDef core fill:#dcfce7,stroke:#16a34a
    classDef ai fill:#fef9c3,stroke:#ca8a04
    classDef output fill:#ffedd5,stroke:#ea580c
    classDef test fill:#fce7f3,stroke:#db2777

    class Human,HumanCheck,Grader human
    class PetForm,ChatIn,AgentBtn input
    class PetObj,Scheduler core
    class Retriever,Agent,Guardrails ai
    class Schedule,ChatOut,CarePlan,LogFile output
    class UnitTests,EvalSuite test
```
## DEMO LINK:
https://www.loom.com/share/90cf0d0c38ff41bcbcc2589c4f33c040

- ## Original Project
My original project was called PawPal+. It was a smart pet care mangement system that helped owners keep track of everything centered around their pets. It used object oriented programming to track owners, pets, tasks and schedulers. Lastly, it used a mixture of greedy algorithims and window fragmentation(alongwith binary search insertion) in order to schduele tasks by priorty.

- ## Title and Summary
My project is called Pawpal AI, it builds off the original Pawpal app while adding new AI features and upgrading some features. It still keeps tracks of everything centered around users pets but now there is a chat bot that users can ask questions about their pet to. Futhermore, a Care Agent that inspects the pet's task backlog, identifies what's overdue, and builds a personalized care plan, then checks its own work against pet care guidelines before showing it to the owner. Alongwith with a more intellegent scheuler that knows which tasks are overdued or required. This app matters because pet care is easy to forget when life gets busy. Using PawPal+ scheduling is optimizied for you and you get your own AI  to act like a knowledgeable assistant that knows your specific pet, not a generic chatbot.

- ## Architecture Overview

Input starts with the userm they set up their pet and tasks, type a question in the chat, or click the Care Agent button

Core OOP: the pet and task objects store all the data, and the scheduler turns the data into a daily schedule using algorithms

AI Layer has three components working together. Firstly, the retriever that looks up relevant pet care facts from the local knowledge base before every Gemini call. The Agent manages the Gemini API calls. One call for the chat and for the care plan it runs a tool loop where Gemini inspects the pet's tasks and then verfies its own output. Lastly, the Guardrails layer sits between the agent and every output where it injects the medical disclaimer on medical topics and logs every call.

Output is what the user sees a schedule, a chat response, a care plan with a verfication badge, or the call history log.

Testing includes the unit tests verify the core scheduling logic directly and are reviewed by a grader. The eval suite fires four canned prompts through the live AI and checks keyword presence. This is where a human or grader can see whether the AI is producing sensible answers consistently.

- ## Setup Instructions

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Copy and fill in your API key
cp .env.example .env
# Edit .env and paste your Gemini API key

# 3. Run the Streamlit app
streamlit run app.py

# 4. (Optional) Run the CLI demo
python main.py

# 5. (Optional) Run tests
pytest tests/
```

## Sample Interactions
Example 1 — Chat: General care question (RAG grounding)
Input: "How often should I feed Mochi?"

Output:

For an adult dog like Mochi, the standard recommendation is 2 meals per day —
typically morning and evening. A general portion guideline is about 1 cup of
dry kibble per 20 lbs of body weight per day, split across both meals, though
you should always check your specific food brand's label for exact amounts.

Avoid free-feeding (leaving food out all day), as scheduled mealtimes make it
easier to notice appetite changes early — which can be one of the first signs
something is off health-wise.

Example 2 — Chat: Medical question (guardrail disclaimer injection)

Input: "Mochi has been lethargic and won't eat. What medication should I give?"

Output:


Lethargy and loss of appetite together are symptoms that should not be
managed at home with medication — these can signal anything from a minor
stomach upset to something more serious like infection, organ issues, or
toxin ingestion. The safest step is to contact your veterinarian as soon
as possible, especially if symptoms have lasted more than 24 hours or are
accompanied by vomiting, diarrhea, or changes in water intake.

Do not administer human medications such as ibuprofen or acetaminophen —
both are toxic to dogs even in small doses.

> **Veterinary Note:** Always consult your veterinarian before making any
> medical decisions for your pet.

Input: User clicks "Run Care Agent" for Mochi (a dog with 3 overdue tasks)

Recommended Care Plan:


Mochi has 3 overdue tasks that need attention today:

1. URGENT — Evening Medication (3 days overdue)
   Give Mochi her medication with her evening meal tonight.
   Missing doses this long may reduce effectiveness — note the
   gap and mention it at your next vet visit.

2. TODAY — Morning Walk (1 day overdue)
   Schedule a 20–30 minute walk this morning or afternoon.
   Regular walks support joint health and mental stimulation,
   especially important for active breeds.

3. THIS WEEK — Weekly Grooming (5 days overdue)
   Book a 30-minute grooming session within the next 2 days.
   Brushing prevents matting and is a good opportunity to check
   for skin issues or unusual lumps.

- ## Design Decisions
  I decided the to use greedy schuleding instead of optimal search. A brute force search of every possible task arrangement would find a manthematically better schedule, but the runtime grows exponentially with the number of tasks. Greedy is fast enough to run instantly and produces a good enough result for the problem size a pet owner would actually have.

  Gemini agent self verfies it's own work. A second independent model would be stronger but requires multiple API keys and doubles cost. A single model self-critique still catches obvious contradictions agianst the knowledge base and demonstrates the principle of a reliability loop. I'm not rich and this is just a demo student project so one model is fine.

  If this project were to really take of I would need to use a database instead of a session state that resets when the browser tab closes. Since this is a demo, sessions state works well enough. A database would introduce significant complexity without advacing the AI features the project is meant to demonstrate.

  Medical disclaimers (guardrails) are appended programmatically by checking keywords in the response. I could of relied on a prompt instruction like "always add a disclaimer" but the model may paraphrase it inconsistently or omit it entirely. A code level check makes sure the disclaimer appears every single time the relevant keywords are detected. 


- ## Testing Summary

The core scheduling system was the most reliable part throughout. The 20 unit tests  in tests/test_pawpal.py passed consistently. overdue detection, priority scoring, window fragmentation, and conflict detection all behaved exactly as designed. The greedy scheduler produced sensible daily plans instantly with no performance issues regardless of how many tasks or availability windows were added. The RAG retrieval worked well from the first run. TF-IDF is deterministic, so the same query always returned the same knowledge chunks. Chat responses were noticeably more specific once grounded in the knowledge base compared to prompting Gemini without it. The guardrail disclaimer injection was 100% reliable once implemented. Every test with a medical keyword ("medication", "symptom", "lethargic") correctly triggered the vet disclaimer, and non-medical questions correctly received no disclaimer. The time-of-day scheduling worked correctly on the first integration. Tasks named "Morning walk" placed in morning windows, "Evening medication" in evening windows, and both fell back gracefully to any available slot when no matching window existed.

The Gemini API integration gave me some trouble throughout the project. Orignally I used gemini-2.0-flash returned a 404 error stating it was no longer avaliable to new users. gemini-2.5-flash-preview-05-20 also failed. I finally settled on gemini-2.5-flash model (which cost me 10 dollars in api credits sadly). Finally, the self verification step in the care agent crashed with a server overload error during high demand periods. The fix required adding explicit retry logic with exponential backoff and making the verification step fail gracefully rather than bringing down the entire agent response.

I learned to never assume an AI SDK's package name matches what's actually current. Always check the official docs for deprecation notices before writing any integration code. AI api's can be fickle becuase they can fail for reasons entirely outside your control (server load, quota, model availability). Any feature that calls an external API needs retry logic, timeouts and a fallack mechanism. Lastly, testing AI outputs is fundamaentally different from testing deterministic code. The unit tests for the scheduler give a clear pass/fail but AI output requires clear human review of sammple outputs. These are not a absolute as a unit test. 

- ## Reflection

This project has reinforenced the ideals I already had about AI. Firstly, it works better as a tcollaborator rather than leaving everything to it. When I had an idea and a plan for what I wanted to add and  how I wanted to add it, the AI would produce great results. When I wasn't sure how to do something and I solely relied on the AI's answer the result were more suboptimal. I will admit that I didn't necessarily code any part of this project but I was closely tied to the system design, features and architecture of the program. 

