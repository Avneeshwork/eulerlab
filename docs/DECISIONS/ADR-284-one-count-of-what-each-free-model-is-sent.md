# ADR-284 — One count of what each free model is sent

- **Context:** The operator, 2026-12-26: "respect the rate limit on gemini helium and other models". Nothing limited requests a minute, each program knew only its own requests, unanswered requests were not counted, and a used-up model was asked again by the next program.
- **Options:** (a) a limiter in each program; (b) a small server all requests go through; (c) one file with a lock.
- **Choice:** (c), `llm/limits.py`. Before each request to a free model it waits for a place in the minute (45 seconds at most, 15 for a question you typed) or moves to the next model. A "too many requests" reply closes that model for every program until the time it names, or until Google's midnight when the day is used up. All requests sent count, answered or not.
- **Helium is kept for hard work:** a `hard_first` model is never a stand-in for another model, so a busy Groq or a skill test cannot spend its day.
- **Groq is last, not first:** the operator, the same day: "why waiting for groq free limit replace with other model". The agents outside research ask Flash-Lite first (500 a day against 100). Groq gets what is about an account, because it keeps nothing, and stands in when the others fail.
- **The autopilot** sends its lists of ideas and papers with brokers' names taken out, since the privacy check reads a broker's name as your account. The check itself is unchanged.
- **Why:** The lock helper already exists, it costs nothing, and it works across the app, the agents and the tests. Limits are in research 313.
- **Cost if wrong:** Helium's own numbers are not published. Too low wastes some of its day; too high gets one refusal, which is then remembered.
