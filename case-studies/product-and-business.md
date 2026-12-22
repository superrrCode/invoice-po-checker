# Product and business decision memo
**Status:** portfolio work sample; no customer, production user or revenue claims.

## Product problem — support agent reliability

The existing support agent must answer accurate shop-policy questions while refusing unsafe or unrelated requests. Its earlier offline evaluation fixture contains 24 hand-written questions. This experiment compares original lexical retrieval scoring (with a shared injection guard) to phrase expansion and stricter ranking. It evaluates section selection and abstention, not LLM response quality. Candidate and newly authored fixture were developed together.

| KPI | Baseline | Candidate |
|---|---:|---:|
| Original fixture correct | 20/24 | 22/24 |
| Original answerable correct | 12/16 | 14/16 |
| Original out-of-scope correct abstentions | 8/8 | 8/8 |
| Additional development fixture | 6/10 | 10/10 |

**Decision:** keep the candidate as an offline experiment until independently collected paraphrases and full agent/API regressions validate it. Two existing questions remain unanswered. The ten additional fixtures are not a statistically independent test set. The experiment does not run a generative model, and a phrase dictionary is domain-specific. Production deployment requires actual authentication, broader security tests and measured latency/cost.

**Product plan:** sample 100 consented, deidentified support interactions across topics (rather than inventing numbers). Label intent, acceptable answer, necessary source and escalation. Track selection accuracy, task completion, false-answer rate, escalation rate, median/p95 latency, per-resolved-task cost, and feedback. Compare baseline and candidate on the same frozen set. Make release contingent on no deterioration in safety and meaningful task-completion gain.

## Commercial hypothesis — evidence-based account qualification

LeadOS addresses manually collected, duplicate-prone account records. The current prototype has transparent rules, sticky opt-out, domain deduplication and review before exporting outreach drafts. Public source discovery, LLM extraction, verification and CRM synchronization are planned, not implemented.

Ideal pilot customer: a small B2B service business with a recurring list-research workflow. Record time per qualified account, duplicates, verified signal precision and approval rate before and after a pilot. Avoid email automation; review drafts manually. An example ROI sensitivity model: 100 accounts/week × two minutes hypothetically saved = 200 minutes/week. At an assumed ₹300/hour labor value that would be ₹1,000/week gross labor value, before any service costs. This is illustrative, not a measured business result.

## Hiring evidence and rationale

- [SigNoz AI GTM Engineer](https://jobs.ashbyhq.com/signoz/f4273207-6f44-40cc-81b0-b1d8b288dc45): enrichment, scoring, CRM automation and correctness.
- [Confer Solutions Junior AI Engineer](https://confersolutions.ai/careers/junior-ai-engineer): building end-to-end, debugging, MCP and personal ownership.
- [Quantrolab AI/ML Intern](https://quantrolab.com/jobs/ai-ml-intern.html): retrieval quality, evaluation, latency and cost.
- [Ascendo AI Solutions Intern](https://www.ascendo.ai/careers/ai-solutions-engineer-presales-intern-india): proof of value, discovery, integration and ROI.
- [BrixiAI Founder’s Office Intern](https://brixi.ai/careers/founders-office-intern): research and evidence-backed decisions.
These listings informed design priorities; this memo is not an eligibility or vacancy-status verification.
