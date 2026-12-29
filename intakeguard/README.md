# IntakeGuard — customer data onboarding reliability lab

**AI-assisted portfolio prototype** built with synthetic records, not a deployed customer integration. It models a common forward-deployed engineering problem: safely import a partner's paginated data, recover from outages, and tell the customer whether every expected record and amount arrived.

## Demo

Python 3.11+; no third-party dependencies, credentials or model API required.

```bash
python -m unittest -v
python intakeguard.py --db demo.sqlite --report report.json
```

The bundled demo deliberately ends in `REVIEW` (exit code 2): six source rows across two pages, three accepted unique records totalling 600 cents, one exact replay, one conflicting ID, and one invalid amount. The manifest matches but two rejected records block automatic approval. See [report_example.json](report_example.json).

For a real local HTTP test, run these commands in separate terminals:

```bash
python fixture_api.py --port 8080 --fail-p2 1
python intakeguard.py --url http://127.0.0.1:8080/events --expected-count 2 --expected-cents 300 --db http-demo.sqlite --batch http --report http-report.json
```

The second page fails once with HTTP 503, then succeeds on retry. The run ends `COMPLETE`: two unique rows, 300 cents, one duplicate, one retry. Rerunning the same batch does not fetch it again. To demonstrate resumption after an exhausted retry budget, restart the fixture with `--fail-p2 4`, use a **fresh batch ID**, run the command twice, and inspect the checkpoint (first run PAUSED; second resumes page two).

## Architecture

```mermaid
flowchart LR
  A[Paginated JSON API] --> B[Bounded retry and page validation]
  B --> C[SQLite transaction]
  C --> D[Schema validation and fingerprint dedupe]
  D --> E[Accepted rows]
  D --> F[Quarantine reason codes]
  C --> G[Durable cursor checkpoint]
  E --> H[Source manifest reconciliation]
  F --> H
  H --> I[Aggregate JSON status + next action]
```

All page writes and the next cursor commit together. A failure before commit leaves the prior checkpoint untouched. The unique tenant/batch/id key prevents exact replay; a different value under the same ID is quarantined rather than overwriting. The report exposes counts, totals and reason codes, not invalid raw payloads. Integer cents avoid floating-point errors. Input size, page count, retry count and timeout are bounded; repeated or invalid cursors halt safely. A restart cannot silently change the agreed manifest.

## Customer handoff

| State | Meaning | Next step |
|---|---|---|
| COMPLETE | Transfer finished, accepted count and cents match manifest, no invalid/conflicting records | Customer reviews/approves |
| REVIEW | Transfer finished but data quality or reconciliation checks failed | Assess reason counts; correct source data in new batch |
| PAUSED | Recoverable or invalid upstream page prevented completion | Resolve issue and rerun identical tenant/batch |
| RUNNING | Transfer underway | Wait for status |

Record-level rejection locations are keyed by source page ordinal and row index, with no raw rejected content persisted. A customer can correlate those coordinates in the original export, correct the source and initiate a new batch. A completed batch is immutable in this prototype.

## Verification

14 unit/integration tests: multi-page transfer, idempotent replay, conflicting and identical duplicates, privacy-preserving rejection, bounded retry, outage/resumption in a new process instance, manifest mismatch, tenant separation, cursor cycles, immutable manifest, strict schema/date/type checks, demo and a real local HTTP 503/retry exercise.

## Honest limitations

- Synthetic data only; no actual enterprise API, customer, production deployment, or throughput claim.
- A single SQLite database is appropriate for this local lab, not a distributed ingestion service. Tenant keys are data separation, not authentication.
- Source manifests are accepted as input; an actual integration needs authenticated manifests, source snapshot/version controls, TLS/authentication and least-privilege storage.
- No raw rejects stored; production quarantine access and retention would require a secure, authorized workflow.
- Retry handles common 429/5xx/timeouts with bounded exponential delay; production would use server Retry-After, jitter, full telemetry and explicit redirect controls.
- Schema is deliberately one USD event type. Real customer schemas require mapping and contract versions.

## Interview walkthrough

1. Why commit rows and the cursor in the same transaction? A crash between them can either lose rows or duplicate them.
2. Why compare fingerprint and ID? Identical replays can be ignored; conflicting replays signal source inconsistency.
3. Why does matching a manifest not automatically mean success? Invalid/conflicting records can hide source problems even when unique totals reconcile.
4. How would you extend this for actual customer data? Add authenticated source snapshots, tenant-specific access controls, secure quarantine, audit logs, manifests and monitored retries.

This is a reviewable learning artifact. Run the demo, read the tests, and explain the design before using it as application evidence.
