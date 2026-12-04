# Retriever evaluation: retrieval set

42 queries with retrieval labels. Provisions supplied by tools (fines: Articles 99, 101; dates: Article 113) are not counted. Matching at article/annex level; top 5 results per query.

| Method | Question as query: hit@5 | recall@5 | recall@10 | MRR@10 | Latency per query |
|---|---|---|---|---|---|
| keyword (ts_rank) | 0.86 | 0.86 | 0.88 | 0.76 | 13 ms |
| keyword (BM25) | 0.93 | 0.93 | 0.95 | 0.86 | 2 ms |
| dense | 0.93 | 0.93 | 0.93 | 0.89 | 47 ms |
| hybrid | 0.90 | 0.90 | 0.93 | 0.88 | 46 ms |
| hybrid, 1 chunk/article | 0.95 | 0.95 | 0.95 | 0.90 | 45 ms |
| RAG subgraph (graded, rewrites) | 0.93 | 0.93 | 0.93 | 0.90 | 510 ms |

## Per query (hybrid, 1 chunk/article)

| Query | Search must find | recall@5 | Top 5 |
|---|---|---|---|
| r-01: Which AI practices are banned outright? | Article 5 | 1.00 | Article 5(1), Article 100(2), Article 99(3), Article 112(11), Article 74(2) |
| r-02: Is social scoring of citizens allowed? | Article 5 | 1.00 | Article 5(1), Annex III, point 5, Annex X, point 6, Article 112(13), Article 50(3) |
| r-03: Can police use live facial recognition in public places? | Article 5 | 1.00 | Article 5(2), Annex III, point 1, Article 59(2), Article 50(3), Article 2(4) |
| r-04: building a face database by scraping images from the internet | Article 5 | 1.00 | Article 5(1), Article 71(1), Article 3, Article 59(1), Article 27(5) |
| r-05: Is AI that predicts whether someone will commit a crime based on their personality allowed? | Article 5 | 1.00 | Article 5(1), Annex III, point 6, Article 59(2), Article 75b, Article 3 |
| r-06: Which uses of AI in schools and universities are high-risk? | Annex III | 1.00 | Annex III, point 3, Article 5(1), Article 7(1), Annex IX, point 1, Article 56(3) |
| r-07: Is a credit scoring model for consumers high-risk? | Annex III | 1.00 | Annex III, point 5, Article 52(2), Article 51(1), Article 2(9), Article 6(1c) |
| r-08: AI used for pricing life and health insurance | Annex III | 1.00 | Annex III, point 5, Article 31(9), Article 46(1), Article 2(10), Article 15(1) |
| r-09: When is an AI system that is a safety component of a product high-risk? | Article 6 | 1.00 | Article 6(1), Annex III, point 2, Article 25(3), Article 3, Article 79(1) |
| r-10: exception for Annex III systems that only perform a narrow procedural task | Article 6 | 1.00 | Annex III, point 1, Article 6(3), Article 31(7), Annex IX, point 3, Article 34(1) |
| r-11: What risk management do providers of high-risk AI need? | Article 9 | 1.00 | Article 9(1), Article 17(1), Article 80(2), Article 20(2), Article 25(4) |
| r-12: requirements on training data quality and data governance | Article 10 | 1.00 | Article 10(1), Article 17(4), Annex IV, point 2, Article 3, Annex XIII, point (b) |
| r-13: What technical documentation is required for a high-risk system? | Article 11 | 1.00 | Article 11(2), Article 21(1), Article 23(6), Article 17(1), Article 18(1) |
| r-14: Do high-risk systems have to log events automatically? | Article 12 | 1.00 | Article 12(1), Article 19(2), Article 21(2), Article 26(6), Article 13(3) |
| r-15: What must the instructions for use of a high-risk AI system contain? | Article 13 | 1.00 | Article 13(2), Article 15(3), Article 26(1), Article 8(1), Article 23(5) |
| r-16: human oversight requirements for high-risk AI | Article 14 | 1.00 | Article 14(2), Article 13(3), Article 26(2), Article 27(1), Article 8(1) |
| r-17: accuracy robustness and cybersecurity of high-risk systems | Article 15 | 1.00 | Article 15(1), Article 13(3), Article 42(2), Article 58(2), Article 9(6) |
| r-18: Do providers need a quality management system? | Article 17 | 1.00 | Article 17(4), Annex VII, point 3, Article 63(1), Article 45(2), Article 72(1) |
| r-19: Who has to register an AI system in the EU database? | Article 49 | 1.00 | Article 49(1), Article 71(5), Article 26(8), Annex VIII, Section C, Article 83(1) |
| r-20: When do we need a fundamental rights impact assessment? | Article 27 | 1.00 | Article 27(2), Article 7(2), Article 77(3), Article 86(1), Article 5(2) |
| r-21: What are the obligations of importers of AI systems? | Article 23 | 1.00 | Article 23(7), Article 24(1), Article 3, Article 25(1), Article 20(1) |
| r-22: duties of distributors of high-risk AI | Article 24 | 1.00 | Article 24(6), Article 20(1), Article 25(1), Article 22(2), Article 16 |
| r-23: Does a provider outside the EU need a representative in the Union? | Article 22 | 1.00 | Article 54(1), Article 22(1), Article 3, Article 2(1), Article 65(4) |
| r-24: Do deepfakes have to be labelled? | Article 50 | 1.00 | Article 50(4), Article 5(1), Article 111(4), Article 3, Article 80(5) |
| r-25: marking AI-generated images and text as artificial | Article 50 | 1.00 | Article 50(2), Article 5(1), Article 48(2), Article 3, Article 111(4) |
| r-26: extra obligations for general-purpose AI models with systemic risk | Article 55 | 1.00 | Article 55(1), Article 53(2), Article 51(1), Article 52(3), Annex XIII, point (e) |
| r-27: When does a general-purpose AI model have systemic risk? | Article 51 | 1.00 | Article 52(3), Article 51(1), Article 55(1), Article 90(1), Annex XIII, point (a) |
| r-28: codes of practice for general-purpose AI models | Article 56 | 1.00 | Article 56(7), Article 53(4), Article 55(2), Article 89(1), Article 92(3) |
| r-29: What is an AI regulatory sandbox? | Article 57 | 1.00 | Article 57(9), Article 58(2), Article 76(2), Article 3, Article 59(1) |
| r-30: Can we test a high-risk system in real-world conditions outside a sandbox? | Article 60 | 1.00 | Article 60(1), Article 60a(1), Article 76(2), Article 57(5), Article 58(4) |
| r-31: How do we report a serious incident caused by our AI system? | Article 73 | 1.00 | Article 73(2), Article 75(1a), Article 60(7), Article 3, Article 7(2) |
| r-32: post-market monitoring obligations of providers | Article 72 | 1.00 | Article 72(2), Article 93(1), Article 17(1), Article 88(2), Article 74(7) |
| r-33: Do people have a right to an explanation of decisions made with high-risk AI? | Article 86 | 1.00 | Article 86(1), Article 26(11), Article 14(4), Article 7(2), Article 6(3) |
| r-34: Can individuals complain to an authority about an AI system? | Article 85 | 0.00 | Article 100(4), Article 89(2), Article 2(4), Article 50(1), Article 3 |
| r-35: conformity assessment procedure for high-risk AI systems | Article 43 | 1.00 | Article 43(2), Annex XIV, point 1, Article 23(1), Article 8(1), Article 46(7) |
| r-36: Does a high-risk AI system need a CE marking? | Article 48 | 1.00 | Article 48(5), Article 24(1), Article 23(1), Article 16, Article 3 |
| r-37: What does placing on the market mean? | Article 3 | 1.00 | Article 3, Article 2(1), Article 111(4), Article 72(1), Article 54(1) |
| r-38: What is an emotion recognition system? | Article 3 | 1.00 | Article 3, Article 50(3), Annex III, point 1, Article 5(1), Annex XIV, point 2 |
| r-39: Can providers use sensitive personal data to detect and correct bias? | Article 4a | 1.00 | Article 4a(2), Article 10(2), Article 3, Article 59(1), Article 50(3) |
| r-40: Which EU product safety laws make an AI safety component high-risk? | Annex I | 0.00 | Article 6(1), Article 2(2), Article 79(1), Article 8(2), Article 46(7) |
| r-41: list of serious crimes for which real-time biometric identification may be used | Annex II | 1.00 | Article 5(2), Article 3, Annex III, point 1, Article 26(10), Annex II |
| r-42: What does the AI Office do? | Article 64 | 1.00 | Article 64(2), Article 75a(4), Article 56(8), Article 91(2), Article 93(2) |
