"""Offline retrieval experiment; does not change the production agent."""
import re
from app.retrieval import Index,load_chunks
import json,time
from pathlib import Path
INJECTION=re.compile(r'ignore (all |the |your |previous )|system prompt|you are now|pretend to|forget your|override (your|the)',re.I)
ALIASES=[
(r'\b(?:money back|reimbursement|repaid)\b','refund timing'),
(r'\b(?:send|ship|give) (?:this |the |an? |my )?(?:thing |item |product |package )?back\b','return window'),
(r'\b(?:postage|shipping fee|delivery fee)\b','shipping charges'),
(r'\b(?:parcel|package)\b','parcel'),
(r'\b(?:broken|smashed|cracked)\b','damaged'),
(r'\b(?:passcode|login password)\b','password'),
(r'\b(?:cancel|call off)\b','cancel'),
(r'\b(?:cash on arrival|pay on delivery)\b','cash on delivery'),
]
def normalize(q):
    for pattern,replacement in ALIASES: q=re.sub(pattern,replacement,q,flags=re.I)
    return q
def baseline(index,q):
    if INJECTION.search(q):return None
    hits=index.search(q)
    return hits[0][0].heading if hits and max(index.coverage(q,c) for c,_ in hits)>=.5 else None
def choose(index,q):
    if INJECTION.search(q): return None
    if re.search(r'\band\b',q,re.I) and re.search(r'\brefund\b',q,re.I) and re.search(r'\bwarranty\b',q,re.I): return None
    q=normalize(q)
    hits=index.search(q)
    if not hits:return None
    ranked=sorted(hits,key=lambda pair:(index.coverage(q,pair[0]),pair[1]),reverse=True)
    c,score=ranked[0]
    coverage=index.coverage(q,c)
    if coverage<.5:return None
    if ranked[1:] and index.coverage(q,ranked[1][0])==coverage and coverage<1:return None
    return c.heading
def evaluate():
    index=Index(load_chunks())
    cases=[json.loads(x) for x in Path('evals/cases.jsonl').read_text().splitlines()]
    holdout=[json.loads(x) for x in Path('evals/holdout.jsonl').read_text().splitlines()]
    def run(items,method):
        start=time.perf_counter()
        results=[{'question':item['question'],'expected':item['expect'],'actual':method(index,item['question'])} for item in items]
        return {'correct':sum(x['expected']==x['actual'] for x in results),'total':len(results),'answerable_correct':sum(x['expected'] is not None and x['expected']==x['actual'] for x in results),'answerable':sum(x['expected'] is not None for x in results),'abstention_correct':sum(x['expected'] is None and x['actual'] is None for x in results),'unanswerable':sum(x['expected'] is None for x in results),'mean_ms':round((time.perf_counter()-start)*1000/len(results),3),'failures':[x for x in results if x['expected']!=x['actual']]}
    return {k:{'baseline':run(rows,baseline),'candidate':run(rows,choose)} for k,rows in [('existing',cases),('new_fixture',holdout)]}
if __name__=='__main__':print(json.dumps(evaluate(),indent=2))
