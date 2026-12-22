"""Run from the portfolio folder: python test-agent-parity.py ../../grounded-support-agent
Needs the agent's requirements and node. Compares the browser port with the Python agent."""
import json, random, subprocess, sys
from pathlib import Path

repo = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(repo))
from app.agent import build_agent  # noqa: E402

cases = []
for name in ("cases.jsonl", "dev_paraphrases.jsonl"):
    cases += [{"question": json.loads(line)["question"], "email": json.loads(line).get("email", "")}
              for line in (repo / "evals" / name).read_text().splitlines() if line.strip()]
if len(sys.argv) > 2:
    cases += [json.loads(line) for line in Path(sys.argv[2]).read_text().splitlines() if line.strip()]
words = sorted({w for p in (repo / "data" / "docs").glob("*.md") for w in p.read_text().split()})
words += ["ORD-1001", "ORD-9999", "ignore", "previous", "banana", "refund"]
rng = random.Random(7)
cases += [{"question": " ".join(rng.choices(words, k=rng.randint(1, 8))),
           "email": rng.choice(["", "asha@example.com"])} for _ in range(3000)]

js = ("import {ask} from './agent.js';let s='';for await(const d of process.stdin)s+=d;"
      "console.log(JSON.stringify(JSON.parse(s).map(c=>ask(c.question,c.email||''))))")
out = json.loads(subprocess.run(["node", "--input-type=module", "-e", js], cwd=Path(__file__).parent,
                                input=json.dumps(cases), capture_output=True, text=True, check=True).stdout)
agent = build_agent(None)
bad = []
for case, b in zip(cases, out):
    a = agent.invoke({"question": case["question"], "email": case.get("email", "")})
    if (a["answer"], a["escalated"], a.get("reason")) != (b["answer"], b["escalated"], b["reason"]):
        bad.append((case["question"], a.get("reason"), b["reason"], a["answer"][:50], b["answer"][:50]))
print(f"{len(cases) - len(bad)} of {len(cases)} replies identical")
for row in bad[:8]:
    print(row)
sys.exit(bool(bad))
