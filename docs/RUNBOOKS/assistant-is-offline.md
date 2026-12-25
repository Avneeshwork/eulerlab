# The assistant says it is off

**Symptom.** The floating button opens, the header reads "Off", and a yellow
box gives a reason. Or an answer comes back red.

**Diagnosis.** The yellow box is the reason. `curl -s localhost:8000/api/assistant/status`
prints the same. Nothing is sent to anyone while it is off.

| Reason shown | Fix |
|---|---|
| No `GROQ_API_KEY` in `.env` | Sign in at console.groq.com, create an API key, and put it in `.env` as `GROQ_API_KEY`. Never put it in `.env.example` |
| A Claude model shows "no key" | Claude is paid. Sign in at console.anthropic.com, load credit, create an API key and put it in `.env` as `ANTHROPIC_API_KEY`. Restart `make api`. Claude needs no ZDR line: Anthropic keeps API data up to 30 days (ADR-095) |
| Claude says "no API credit left" or "the key was refused" | Add credit or replace the key in the Anthropic console. Pick Groq meanwhile |
| Turn on Zero Data Retention | In the Groq console open Settings, then Data Controls, and turn on Zero Data Retention. Then add `EULERLAB_ASSISTANT_ZDR=1` to `.env`. The code cannot see the Groq setting; this line is your statement that you turned it on |
| Not an approved host | `config/llm.yaml` points `assistant` at a host whose data terms were not read. Point it back at `groq`, or read ADR-064 before adding a host to `chat.ALLOWED_HOSTS` |
| Today's free requests are used up | Groq gives each free model 100 requests a day (research 295; it was 1,000). The assistant tries the second Groq model by itself, so both are spent. Wait for the time it names, or pick a Claude model (paid) |
| The request is larger than the model takes in a minute | One question, with what is on the screen, passed Groq's 8,000 tokens a minute. It has already tried the other free model. Start a new chat (an old one is sent again with every question), or pick a Claude model (paid) |
| The free quota is used up | Wait a minute. OpenRouter's free models allow 20 requests a minute and 50 a day (1,000 a day once 10 credits have ever been bought). One question uses one to six requests |
| HTTP 401, Invalid API Key | The key is not a Groq key. Groq keys start with `gsk_`. A key starting `xai-` is from xAI (the Grok model), a different company. Seen 2026-10-12 |
| HTTP 403, error code 1010 | Cloudflare refusing Python's default user agent. Fixed 2026-10-12: `chat.USER_AGENT`. If it returns, that header was dropped |
| No zero-retention endpoint serves the model | OpenRouter refused before sending the prompt. Model IDs and endpoint policies change. In Tools → Research Library, choose a current entry under **Current OpenRouter free models with ZDR**; EulerLab loads it from OpenRouter's live filtered catalog. The request still enforces ZDR and data-collection denial. If the list is empty, use a ready local model or a Groq model only after ZDR is enabled in Groq and `EULERLAB_ASSISTANT_ZDR=1` is set. See research 080. |
| No `OPENROUTER_API_KEY` in `.env` | Create a key at openrouter.ai and add it |
| Could not reach the host | No internet, or the name could not be looked up. Seen 2026-10-12 as `[Errno 8] nodename nor servname provided`; it cleared by itself. Check the connection and ask again |
| The API is not running | Start it: `make api` |
| HTTP 400 naming a tool | The model wrote a bad tool call. Ask again, or more simply. If it repeats, change `model` under `groq` in `config/llm.yaml` to `openai/gpt-oss-120b` |

After editing `.env`, restart the API so it reads the new values.

## The button is not on the screen

Seen 2026-10-12. The button was in the page but had no colour, size or
position: its styles use tokens (`--ink`, `--s5`) that exist only inside the
`.terminal` element, and it had been mounted in the root layout, outside it.
It now sits in `web/app/terminal/layout.tsx`. A new page outside `/terminal`
would need its own mount inside an element that defines those tokens.

## The question box fills the panel

Seen 2026-10-12. `web/app/globals.css` gives every `textarea` a 300px minimum
height and full width. `assistant.css` undoes each by name under
`.asst-panel`. A new form control in the panel needs the same care.

## Adding a fixed model to the list

The floating Assistant's fixed Model list is `config/llm.yaml`. Research Library's OpenRouter list is fetched from the current ZDR catalog instead of being copied into config.

1. Add a block under `providers` with a `name`, `base_url`, `model` and
   `api_key_var`. Copy `openrouter-private` and change the `model` line to
   try another OpenRouter model with the same key.
2. Put the key in `.env` under the name in `api_key_var`. Restart the API.
3. Open the panel. The model is in the list. If it is greyed out, the words
   after it say why: `no key`, `host not approved`, `retention not confirmed`.

`host not approved` is deliberate. A key is not enough: the assistant sends
your numbers, so a new host (OpenAI, xAI, any other) is added to
`chat.ALLOWED_HOSTS` only after its data terms are read and recorded, as
research 073 did for Groq and OpenRouter. The list shows only that a model
passes the locks, not that it answers; no request is sent until you ask.

**Prevention.** `tests/test_assistant.py` pins the locks. The status route
never sends a probe, so opening the panel costs no quota.

**To switch it off:** remove `EULERLAB_ASSISTANT_ZDR` from `.env`.

## Research Library: "No model could answer"

Seen 2026-10-17. The paper draft and **AI code & backtest** try several models
before they give up (`chat.complete_any`), so this message means every one
failed. It ends with one line per model saying why.

| Line says | Fix |
|---|---|
| `groq returned HTTP 401` | Replace `GROQ_API_KEY` in `.env` (see the table above). Groq is fast and the most dependable fix |
| `ollama: Nothing is listening` | Install Ollama (ollama.com), `ollama pull qwen2.5-coder:7b` (about 4.7 GB), then `ollama serve`. Free, private, no quota |
| `skipped, refused within the last half hour` | That model turned a request away recently. Restart the API (`make api`) to forget, or wait |
| `free quota is used up` | Wait a minute; 50 free requests a day without credits |
| `ran out of room` / `took longer than 150 seconds` | A slow free model. Another try may pick a different one |

The agents have one more model to try, `agent_backup` in `config/llm.yaml`
(ADR-242). It is paid: it needs `ANTHROPIC_API_KEY` with credit and room in the
month's budget. A run it answered says "groq did not answer; claude-haiku did".

The diagnosis without the page: `uv run python -c "from eulerlab.assistant import chat; print(chat.complete_any('Reply OK.', 'ping').model)"`.
