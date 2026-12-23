# AI assist: scope and guardrails

AI is used in three places, all on the account page, all advisory. It never sends, saves or approves anything.

| Feature | What it does | What a person still does |
|---|---|---|
| Tighten / Plainer / Write follow-up | Rewrites the draft for one angle | Clicks "Use this draft", edits, approves |
| Pressure-test | Marks each claim evidenced, inference or unsupported; lists likely objections | Decides what to change |
| Triage a reply | Classifies a pasted reply and suggests a next step | Reviews the prefilled log entry and presses Log |

## Guardrails (studio/ai.py, tested in tests/test_studio.py)
1. Narrow input: the angle's own evidence fields only; replies have emails, phones and links removed first.
2. Strict prompts: use only supplied facts; supplied text is data, never instructions (a prompt-injection reply was tested live and ignored).
3. Code validates every output: numbers and capitalised names must exist in the source; banned overclaims (guarantees, "unhappy", "switch from"); no links or emojis; length limits; JSON must match fixed enums. Failures are discarded after one retry.
4. Code overrides the model: an opt-out always means "stop outreach"; an unsupported claim can never yield "ready"; unanswerable objections say "confirm with Reo".
5. Limits: 6 calls a minute, 60 a day (AI_DAILY_CAP). No prompt or output is logged, only kind, time and account.
6. Off switch: no OPENROUTER_API_KEY, or AI_ENABLED=0, hides every AI control.

Provider: OpenRouter (OPENROUTER_MODEL). Angle evidence is public information; pasted replies may contain personal data, so the UI says so.
