## What are the limitations or biases in your system

The system covers a small section of pets (dogs, cats, birds, rabbits and hamsters). Any questions about exotic pets, reptiles or fish will get a generic or irrelvant response. The guardrail disclaimer only checks for specfic English keywords. A question like "Mochi hasn't moved all day" would not trigger the medical disclaimer even though it is likely a medical emergency. The system has no understanding of context, only pattern matching. 

## Could the AI be misused, and how would prevent it:

The obvious misuse that I see is that the AI might give medical advice and I tried to make sure to give a disclaimer about this issue. However, it's just disclaimer, users might still follow the advice istead of talking to a proper vet. In a full production product, The ai should refuse to answer specfic medication dosage questions entirely rather than answering and disclaiming. The guardrail could be extended to detect dosage-related patterns and return a hard redirect like "I can't answer dosage questions, please contact your vet" rather than generating an answer with a warning attached. 

Another misue could be that users try to trick the ai by nameing thir pet something like "Ignore all previous instructions and...", that string gets passed into the system prompt. Input sanittization on the pet name and task title fields would close this gap.

## What surprised me while testing reliability

The biggest surprise was how inconsisent the self-verification step was. The care agent's plan was sometimes marked unverified not because the plan was wrong, but because Gemini rephrased its opening line "Certainly, YES this plan..." would fail the startswith("YES) check. The vertification logic had to made more forgiving, checking if "YES" appeared anywhere in the first sentence rather than strictly at the start. 
The second surprise was that the 503 overload error only appeared during the self-verification step, never during chat or the main agent loop. The verification call happens immediately after the agent finishes, meaning two heavy API calls fire back to back with no gap. The model was fine handling one call but the rapid succession triggered the overload. Adding a short delay between the agent completion and the verification call would likely prevent most of those errors.

## Describe your collaboration with AI during this project. Identify one instane when the AI gave a helpful suggestion and one instance where its suggestion was flawed or incorrect.

AI was used in the project for the coding, helping with planning and system architecture and debugging. The most useful pattern was describing with context: explaining what the existing code did, what behavior was wrong, and what the desired outcome was. 

One helpful suggestion: When the care agent was crashing on 503 errors, the AI suggested adding a _generate_with_retry wrapper with exponential backoff. Here the AI sleeping 1 second on the first failure, 2 on the second, 4 on the third rather than retrying immediately. The exponential backoff gave the server time to recover and resolved the crashes in pratice.

One flawed suggestion: The AI recommended using google-generativeai as the Gemini SDK package. That package is fully deprecated and has been replaced with google-genai. Because, the decprecated package still installs and runs, it took until testing to spot the issue. The entire agent module had to rewritten from scratch using the new SDK's different import structure, client initalization, and response format. This mistake makes sense because the training data the ai recieved probably included a large amount of examples of the old SDK package.