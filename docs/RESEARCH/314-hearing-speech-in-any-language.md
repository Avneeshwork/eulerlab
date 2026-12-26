# 314 — How can the app hear Hindi, English and both without being told which?

**Date:** 2026-12-26 · **Confidence:** high for the limits and terms.

## Sources

| Source | URL | Fetched | Type |
|---|---|---|---|
| Groq speech to text | https://console.groq.com/docs/speech-to-text | 2026-12-26 (copy of 2026-12-25) | Primary |
| Groq, your data | https://console.groq.com/docs/your-data | 2026-12-26 | Primary |
| Groq rate limits | https://console.groq.com/docs/rate-limits | 2026-12-26 (copy of 2026-12-25) | Primary |
| The operator's last 15 talks, from the trace store | (measured) | 2026-12-26 | Measured |

The pages were read through a summariser.

## Findings

1. A browser's speech recognition takes one language, set beforehand. Three of the 15 questions look misheard ("Hello kitten but that's activities").
2. Whisper large v3 and its turbo version are multilingual, and `language` is optional. Browser recordings (webm, mp4) are accepted, up to 25 MB.
3. Free: 10 requests a minute, 100 a day and two hours of sound a day, for each model.
4. Speech is covered by Zero Data Retention.
5. Of the 15 answers, five were English to a Hindi or Hinglish question, one read out a column name (`beats_luck_bar 1`), one held about 15 figures, and a greeting got a market report.

6. On the operator's Groq account both speech models are switched off (403, `model_permission_blocked_org` for the first). Only the owner can allow them, at https://console.groq.com/settings/limits. The app says so and uses the browser's ear. The operator allowed them the same day.
7. With them on, three recordings by Mac voices were heard in their own language in half a second. A prompt of English names cost Hindi words ("कल" lost, "भाई" heard as "हाई"). No prompt kept them but misspelled Nifty. A Hindi sentence with the English names kept both, though that test shared words with its prompt.
8. Three seconds of quiet noise came back as Portuguese ("Obrigado.") with a low chance of silence, so a language other than Hindi, its neighbours or English is taken for noise.

## Not found

- Whether Whisper writes this operator's Hindi in Hindi or Urdu letters. It is asked again as Hindi when other letters come back.

## Decision

ADR-285.
