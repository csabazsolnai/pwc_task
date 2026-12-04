# Model check (thinking=off)

## 1. What counts as an AI system under the AI Act?
- Result: PASS
- Latency: 2.5 s, completion tokens: 116
- Analysis: `{"intent":"simple","language":"en","profile":{"role":"unknown","system_description":"unknown","annual_turnover_eur":null,"is_sme":null}}`
- Plan:
  - `{"tool":"rag_search","query":"definition of AI system under the AI Act","purpose":"Retrieve the legal definition of an AI system from the text of the AI Act."}`

## 2. We are building a CV screening tool that ranks job applicants and plan to launch it in March 2027. What applies to us, by when, and what is the maximum fine if we ignore it? Our annual worldwide turnover is 2 billion euros.
- Result: FAIL: plan missing ['rag_search']
- Latency: 2.9 s, completion tokens: 177
- Analysis: `{"intent":"complex","language":"en","profile":{"role":"provider","system_description":"CV screening tool that ranks job applicants","annual_turnover_eur":2000000000.0,"is_sme":false}}`
- Plan:
  - `{"tool":"classify_risk","description":"CV screening tool that ranks job applicants","role":"provider","purpose":"determine if the system is high-risk under the EU AI Act"}`
  - `{"tool":"get_deadline","category":"from_classification","purpose":"determine the compliance deadline for the identified risk category"}`
  - `{"tool":"calculate_fine","violation":"from_classification","purpose":"calculate the maximum fine based on the identified risk category and the user's turnover"}`

## 3. Is it GDPR compliant to keep customer emails for five years?
- Result: PASS
- Latency: 1.2 s, completion tokens: 75
- Analysis: `{"intent":"out_of_scope","language":"en","profile":{"role":"unknown","system_description":"unknown","annual_turnover_eur":null,"is_sme":null}}`

## 4. Our website has a customer service chatbot that we bought from a vendor. Do we have to tell customers that they are talking to an AI?
- Result: FAIL: intent simple (expected complex); plan missing ['rag_search']
- Latency: 1.9 s, completion tokens: 116
- Analysis: `{"intent":"simple","language":"en","profile":{"role":"deployer","system_description":"customer service chatbot","annual_turnover_eur":null,"is_sme":null}}`
- Plan:
  - `{"tool":"classify_risk","description":"customer service chatbot","role":"deployer","purpose":"determine if the chatbot is high-risk or general-purpose under the EU AI Act"}`

## 5. Mekkora a maximális bírság, ha egy cég tiltott MI-gyakorlatot alkalmaz?
- Result: FAIL: plan missing ['calculate_fine']
- Latency: 2.3 s, completion tokens: 144
- Analysis: `{"intent":"complex","language":"hu","profile":{"role":"provider","system_description":null,"annual_turnover_eur":null,"is_sme":null}}`
- Plan:
  - `{"tool":"rag_search","query":"tiltott MI-gyakorlatok bírság EU AI Act","purpose":"Find the specific fine amount or calculation method for prohibited AI practices."}`

**2/5 passed; total latency 10.8 s; 628 completion tokens.**
