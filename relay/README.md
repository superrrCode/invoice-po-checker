# Relay — durable coordination for competing AI workers (prototype)

**Problem:** when two independent assistants share a job-search or business workflow, a spreadsheet alone cannot make claiming work atomic. A disconnected worker may return after its assignment expires. Retried requests can also produce duplicate drafts or conflicting records.

Relay is a local task broker with a real MCP adapter. It coordinates task state; it deliberately does not send email, submit jobs, call a model, or perform any outside action. The queue stores data and results in SQLite; an operator reviews drafts independently.

## Architecture

```mermaid
flowchart LR
  A[MCP client A] --> M[MCP tools]
  B[MCP client B] --> M
  M --> Q[Transactional queue]
  Q --> D[(SQLite WAL)]
  R[Local reviewer CLI] --> Q
  Q --> E[Audit events]
```

Atomic claim under BEGIN IMMEDIATE; unique idempotency key and strict payload equality; leased assignment with per-attempt fencing token; finite attempts; idempotent result replay; review gate and event records. A stale worker cannot commit using an expired token. External effects are not covered: exactly-once result recording does not imply exactly-once email delivery.

## Run
Python 3.11+; standard-library queue and benchmark. MCP adapter additionally uses the pinned Python SDK.
```sh
python -m pip install -r requirements.txt
python -m unittest -v
python chaos.py
python mcp_server.py ./relay.db
```
The last command starts stdio MCP (not an HTTP service). On a local MCP-capable host point the server command to the Python executable with absolute paths to mcp_server.py and a shared relay.db. Two independent local processes can connect to the same file. The test suite demonstrates a real two-client MCP handoff using SDK client subprocesses. ChatGPT and Claude account-level integrations are **not** configured or verified; connecting each host may require different support or an authenticated remote deployment.

Reviewer: `python review.py relay.db list` / `python review.py relay.db approve 1` / `python review.py relay.db reject 1` / `python review.py relay.db audit 1`. The MCP tools intentionally omit approval. This is a local trust boundary, not multi-tenant access control; a client with arbitrary filesystem access can bypass it.

## Evaluation
`chaos.py` creates a fresh database, submits 300 synthetic tasks twice, simulates 30 abandoned leases using a controllable clock, then launches 8 concurrent threads. Every result is attempted twice, and all stale tokens are tested. 60 of the tasks require local review. All expected results are deterministic and checked; no model is called. See benchmark.json for the measured run and test-results.txt for the complete suite. Measured throughput concerns the local queue and a trivial fixture computation only, not LLM or external-service latency. The clock is simulated for recovery, so these numbers do not measure real outage duration.

## Example real use case (not yet connected)
A research agent enqueues a company/role record with a stable deduplication key; a verifier claims and validates it; the operator reviews the result before an application is prepared. Keep personal data and credentials out of a public repo and all benchmark fixtures synthetic.

## Next milestones
- Actual user pilot with anonymized traces; compare against spreadsheet-only coordination.
- OAuth/authenticated remote transport with separate worker/reviewer identities, task-level authorization, redaction, rate limits, database backup, lease renewal and explicit failure/retry policies.
- Real multi-agent research/verification workflow with model/tool traces, groundedness evals, latency and cost. Measure quality separately from task infrastructure.
- Reviewer dashboard and public demo with synthetic data only.
- Tests across Windows/Linux plus secure deployment guide. This repo has not been independently audited, publicly hosted, or market-validated.

The implementation is AI-assisted. A portfolio owner should disclose that, run it personally, explain the trade-offs and make/verify an independent contribution before claiming project ownership.
