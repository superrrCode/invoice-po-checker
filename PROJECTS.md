# Applied AI engineering projects

Three small, reproducible engineering studies covering task coordination, retrieval reliability and revenue operations.

| Project | Design | Results |
| --- | --- | --- |
| [Relay](relay/) | SQLite task broker with atomic claims, lease fencing and an MCP adapter | 14 tests; 300 synthetic tasks completed |
| [LeadOS](leados/) | Local account qualification and CRM workflow with evidence, deduplication, source checks and approval | 14 tests |
| [Support retrieval lab](support-lab/) | Offline comparison of lexical and phrase-expanded retrieval | 20/24 → 22/24 correct; 8/8 abstentions retained |

The [product decision memo](case-studies/product-and-business.md) explains release criteria and the proposed pilot for LeadOS. The [browser demo](portfolio/) illustrates account scoring with fictional inputs.

## Reproduce

Each project README specifies dependencies, commands and measured results. Relay and LeadOS are local prototypes; the retrieval experiment uses a small, hand-written corpus and has not been integrated into the original agent.

The benchmarks are development fixtures, not evidence of customer adoption, production performance or model quality. No live outreach or external CRM integration is enabled.
