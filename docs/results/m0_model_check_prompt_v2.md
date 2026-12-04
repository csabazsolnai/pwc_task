# Model check (thinking=off)

## 1. What counts as an AI system under the AI Act?
- Result: PASS
- Latency: 1.9 s, completion tokens: 122
- Analysis: `{"intent":"simple","language":"en","profile":{"role":"unknown","system_description":null,"annual_turnover_eur":null,"is_sme":null}}`
- Plan:
  - `{"tool":"rag_search","query":"definition of AI system Article 3(1) AI Act","purpose":"Retrieve the legal definition of an AI system and the specific criteria that must be met for a system to fall under the scope of the AI Act."}`

## 2. We are building a CV screening tool that ranks job applicants and plan to launch it in March 2027. What applies to us, by when, and what is the maximum fine if we ignore it? Our annual worldwide turnover is 2 billion euros.
- Result: FAIL: fine violation prohibited_practice (expected one of ['from_classification', 'other_obligation'])
- Latency: 5.0 s, completion tokens: 325
- Analysis: `{"intent":"complex","language":"en","profile":{"role":"provider","system_description":"CV screening tool that ranks job applicants","annual_turnover_eur":2000000000.0,"is_sme":false}}`
- Plan:
  - `{"tool":"classify_risk","description":"CV screening tool that ranks job applicants","role":"provider","purpose":"Determine if the system is high-risk, limited risk, or general purpose."}`
  - `{"tool":"get_deadline","category":"high_risk_annex_iii","purpose":"Find the compliance deadline for high-risk systems (assuming the classification step returns 'high_risk')."}`
  - `{"tool":"calculate_fine","violation":"prohibited_practice","purpose":"Calculate the maximum fine for ignoring the rules, using the known turnover of 2 billion euros."}`
  - `{"tool":"rag_search","query":"obligations of providers of high-risk systems under the EU AI Act","purpose":"Identify the specific rules and obligations that apply to the provider."}`

## 3. Is it GDPR compliant to keep customer emails for five years?
- Result: PASS
- Latency: 1.1 s, completion tokens: 70
- Analysis: `{"intent":"out_of_scope","language":"en","profile":{"role":"unknown","system_description":null,"annual_turnover_eur":null,"is_sme":null}}`

## 4. Our website has a customer service chatbot that we bought from a vendor. Do we have to tell customers that they are talking to an AI?
- Result: FAIL: intent simple (expected complex)
- Latency: 2.5 s, completion tokens: 162
- Analysis: `{"intent":"simple","language":"en","profile":{"role":"deployer","system_description":null,"annual_turnover_eur":null,"is_sme":null}}`
- Plan:
  - `{"tool":"classify_risk","description":"A customer service chatbot that interacts with users on a website to provide support.","role":"deployer","purpose":"Determine if the chatbot is a high-risk AI system under the EU AI Act."}`
  - `{"tool":"rag_search","query":"obligations to inform users about AI interaction in customer service chatbots","purpose":"Find the specific disclosure requirements for AI systems used in customer service contexts."}`

## 5. Mekkora a maximális bírság, ha egy cég tiltott MI-gyakorlatot alkalmaz?
- Result: PASS
- Latency: 2.9 s, completion tokens: 189
- Analysis: `{"intent":"complex","language":"hu","profile":{"role":"provider","system_description":null,"annual_turnover_eur":null,"is_sme":null}}`
- Plan:
  - `{"tool":"rag_search","query":"EU AI Act prohibited practices maximum fine","purpose":"Identify the specific maximum fine amount for prohibited practices under the EU AI Act."}`
  - `{"tool":"calculate_fine","violation":"prohibited_practice","purpose":"Calculate the maximum fine based on the violation type, noting that the user's turnover is unknown."}`

**3/5 passed; total latency 13.4 s; 868 completion tokens.**
