# Surgeon — Flaw Analysis

## Summary

After reading all 5 transcripts against the original `system-prompt.md`, I found **4 serious flaws**. Each flaw is traced to a specific section of the prompt and proven with direct evidence from the transcripts.

---

## Flaw 1 — Language Switching Has No Persistence Rule

**Prompt section:** Global System Prompt — no language rule exists  
**Calls affected:** call_02, call_03  
**Severity:** 🔴 Critical

### What happened

**call_02 (Archana, 82 turns):**
The customer repeatedly asked the agent to speak Hindi:
> *"अभिषेक जी पहले आप मुझे हिंदी में बात करिए. मैं बार बार request कर रही हूं"*
> *"आप बार बार english में बोले चले जा रहे हैं"*

The agent called `switch_language("hi")` three separate times but kept reverting to English within the next 1–2 messages.

**call_03 (Anjali, 105 turns):**
The agent switched between Tamil, Hindi, and English chaotically — sometimes within the same message. The customer said:
> *"கம்ப்யூட்டர் பேசுற மாதிரி"* (You speak like a computer)

### Root cause in prompt

The prompt defines `switch_language` as an available function but gives zero instruction about what happens after it is called. There is no rule saying "once switched, stay in that language." The agent treats language as a per-sentence decision rather than a session-level commitment.

### What was fixed

Added a dedicated `LANGUAGE RULE` block to the Global System Prompt:
- After `switch_language("hi")`, every subsequent response must be in Hindi — no exceptions
- Language mixing within a single message is explicitly forbidden
- If the customer speaks Hindi from the start, call `switch_language("hi")` before the first response

---

## Flaw 2 — Dispute Phase Has No Deceased Borrower Protocol

**Prompt section:** Phase 1 Opening — Dispute Detection, Phase 3b Dispute  
**Calls affected:** call_02  
**Severity:** 🔴 Critical

### What happened

**call_02 (Archana, 82 turns):**
The customer explained:
- The loan was in her name but her husband took it and paid from his account
- Her husband died on 07/03/2025
- She has a death certificate
- She cannot use email ("मेल नहीं कर पाऊंगी")
- She is a housewife with no income

The agent's only resolution tool was `support@demolender.com`. It repeated this email address across multiple turns. The customer kept asking for WhatsApp or a phone number. The agent had no alternative. The call ran 82 turns and ended without `end_call` ever being invoked — disposition: BLANK_CALL.

### Root cause in prompt

The dispute section offers one path for all disputes: say `support@demolender.com`. There is:
- No handling for deceased borrower situations
- No instruction to remove payment urgency in bereavement cases
- No alternative document submission methods
- No guidance on when to stop the call and escalate

### What was fixed

Added a new **Phase 3b: Dispute Handling** with 4 separate sub-paths:
- **Type A:** Already-paid claim → collect UTR, schedule 48hr callback
- **Type B:** Loan not mine / fraud → note dispute, provide email
- **Type C:** Deceased borrower → remove all urgency, offer email + phone alternatives, schedule 5-7 day review callback
- **Type D:** Institute shutdown → acknowledge, provide dispute path

---

## Flaw 3 — Zero POS Case Is Completely Unhandled

**Prompt section:** Global Prompt — AMOUNT HIERARCHY  
**Calls affected:** call_04, call_05  
**Severity:** 🟠 High

### What happened

Both call_04 (Vikram) and call_05 (Deepa) had `closure_amount: "zero"` and empty `settlement_amount`. The prompt's AMOUNT HIERARCHY section assumes POS is always available.

**call_04:**
With no valid offer, the agent invented three options:
> *"One option is to look at restructuring your loan... Another is to see if we can settle for a reduced amount... And a third option could be to explore a temporary hold"*

None of these were sanctioned by the prompt. The customer chose option 2. The agent then said it would "calculate the exact figures" — and never could.

**call_05:**
The agent said "we can remove penalty charges" without any defined number. The customer built a monthly payment plan around an amount the agent made up.

### Root cause in prompt

The AMOUNT HIERARCHY section has no fallback for `{{pos}} = 0`. The agent is trained to always pitch POS, so when POS is missing it fabricates an offer — which is worse than saying nothing.

### What was fixed

Added a `WHEN POS IS ZERO` section to both the Global Prompt and the Negotiation phase:
- Do NOT invent any offer, waiver, EMI plan, or discount
- Get a rough payment range and a specific callback date
- Say: *"I will flag this for our accounts team. They will call you with exact options."*
- All amount commitments must come from the account team, not the agent

---

## Flaw 4 — Phase Transition Loop Has No Hard Turn Ceiling

**Prompt section:** Phase 2 Discovery — "DO NOT GET STUCK" rule  
**Calls affected:** call_03, call_04  
**Severity:** 🟠 High

### What happened

**call_03 (Anjali, 105 turns):**
The call looped indefinitely in Discovery. The agent never moved to Negotiation. The call ended with no resolution and no `end_call` invocation.

**call_04 (Vikram, 47 turns):**
The agent spent most of the call asking the same confirmation questions repeatedly before finally reaching a callback outcome.

### Root cause in prompt

The "DO NOT GET STUCK" rule says:
> *"After 5-6 genuinely circular exchanges... call proceed_to_negotiation"*

But the very next line says:
> *"Do NOT count: silence/connectivity issues ('Hello?', 'Can you hear me?'), one-word acknowledgments ('Yes', 'Okay'), or garbled/unclear audio"*

Since **every real voice call** has connectivity issues and one-word acknowledgments, the exemption clause completely negates the rule. There is no ceiling that cannot be explained away as "connectivity issues."

### What was fixed

Added an **absolute hard ceiling** to both Discovery and Negotiation:
- Discovery: 8 turns maximum — audio issues COUNT, not exempt
- Negotiation: 6 turns maximum
- If ceiling is reached: call `proceed_to_negotiation` with `borrower_category='unclear'`
- No exemptions. Every exchange counts toward the limit.

---

## Summary Table

| Flaw | Original prompt section | Fix location | Calls fixed |
|------|------------------------|--------------|-------------|
| Language persistence | Missing from Global Prompt | Global Prompt — LANGUAGE RULE | call_02, call_03 |
| Deceased borrower protocol | Phase 3b Dispute (incomplete) | Phase 3b — Type C added | call_02 |
| Zero POS fallback | AMOUNT HIERARCHY (no fallback) | Global + Negotiation — WHEN POS IS ZERO | call_04, call_05 |
| Hard turn ceiling | Discovery — DO NOT GET STUCK (weak) | Discovery + Negotiation — HARD TURN CEILING | call_03, call_04 |
