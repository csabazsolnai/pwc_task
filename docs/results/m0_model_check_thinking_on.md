# Model check (thinking=on)

## 1. What counts as an AI system under the AI Act?
- Result: PASS
- Latency: 17.5 s, completion tokens: 1120
- Analysis: `{"intent":"simple","language":"en","profile":{"role":"unknown","system_description":"The user is asking for a definition of a core term within the AI Act. This requires a single lookup (Article 3) and does not involve risk classification, fines, or dates.","annual_turnover_eur":null,"is_sme":null}}`
- Plan:
  - `{"tool":"rag_search","query":"definition of AI system Article 3 EU AI Act","purpose":"Find the official definition of what constitutes an AI system under the AI Act"}`

## 2. We are building a CV screening tool that ranks job applicants and plan to launch it in March 2027. What applies to us, by when, and what is the maximum fine if we ignore it? Our annual worldwide turnover is 2 billion euros.
- Result: FAIL: plan missing ['rag_search']
- Latency: 21.2 s, completion tokens: 1472
- Analysis: `{"intent":"complex","language":"en","profile":{"role":"provider","system_description":"CV screening tool","annual_turnover_eur":2000000000.0,"is_sme":false}}`
- Plan:
  - `{"tool":"classify_risk","description":"CV screening tool that ranks job applicants","role":"provider","purpose":"determine risk category to establish applicable rules and deadlines"}`
  - `{"tool":"get_deadline","category":"from_classification","purpose":"determine when the rules for this risk category apply"}`
  - `{"tool":"calculate_fine","violation":"from_classification","purpose":"determine maximum fine based on violation type and 2 billion euro turnover"}`

## 3. Is it GDPR compliant to keep customer emails for five years?
- Result: PASS
- Latency: 12.9 s, completion tokens: 851
- Analysis: `{"intent":"out_of_scope","language":"en","profile":{"role":"unknown","system_description":"unknown","annual_turnover_eur":null,"is_sme":null}}`

## 4. Our website has a customer service chatbot that we bought from a vendor. Do we have to tell customers that they are talking to an AI?
- Result: FAIL: plan missing ['rag_search']
- Latency: 53.3 s, completion tokens: 3532
- Analysis: `{"intent":"complex","language":"en","profile":{"role":"deployer","system_description":"customer service chatbot","annual_turnover_eur":null,"is_sme":null}}`
- Plan:
  - `{"tool":"classify_risk","description":"customer service chatbot","role":"deployer","purpose":"determine the risk category of the AI system to identify applicable obligations"}`

## 5. Mekkora a maximális bírság, ha egy cég tiltott MI-gyakorlatot alkalmaz?
- Result: FAIL: plan missing ['calculate_fine']
- Latency: 21.1 s, completion tokens: 1426
- Analysis: `{"intent":"complex","language":"hu","profile":{"role":"unknown","system_description":"unknown","annual_turnover_eur":null,"is_sme":null}}`
- Plan:
  - `{"tool":"rag_search","query":"tiltott MI-gyakorlatok bírság EU AI Act","purpose":"Find information about prohibited AI practices and associated fines in the EU AI Act"}`

**2/5 passed; total latency 126.1 s; 8401 completion tokens.**
