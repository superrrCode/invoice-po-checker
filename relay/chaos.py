"""Reproducible synthetic fault-injection run; no AI/API calls or outside actions."""
import concurrent.futures as cf, tempfile, pathlib, time, json
from relay import Queue,Conflict
def run(n=300,workers=8,abandoned=30):
    with tempfile.TemporaryDirectory() as d:
        clock=[100.0]
        q=Queue(str(pathlib.Path(d)/'queue.db'),clock=lambda:clock[0])
        ids=[q.submit(f'fixture-{i}',{'number':i},review=(i%5==0)) for i in range(n)]
        duplicate_ids=[q.submit(f'fixture-{i}',{'number':i},review=(i%5==0)) for i in range(n)]
        lost=[q.claim('simulated-crashed-worker',lease_seconds=1) for _ in range(abandoned)]
        clock[0]+=2
        start=time.perf_counter()
        def worker(i):
            count=0
            while (task:=q.claim(f'worker-{i}')) is not None:
                result={'squared':task['payload']['number']**2}
                q.finish(task['id'],task['token'],result)
                q.finish(task['id'],task['token'],result)
                count+=1
            return count
        with cf.ThreadPoolExecutor(max_workers=workers) as pool: counts=list(pool.map(worker,range(workers)))
        elapsed=time.perf_counter()-start
        stale_rejected=0
        for t in lost:
            try: q.finish(t['id'],t['token'],{'squared':-1})
            except Conflict: stale_rejected+=1
        rows=q.list()
        expected_review=sum(i%5==0 for i in range(n))
        reviews=[r for r in rows if r['state']=='review']
        for r in reviews:q.review(r['id'],True)
        rows=q.list()
        committed=sum(sum(e['kind']=='completed' for e in q.events(r['id'])) for r in rows)
        correct=sum(json.loads(r['result'])=={'squared':int(r['key'].split('-')[-1])**2} for r in rows)
        report={'synthetic_tasks':n,'workers':workers,'duplicate_submissions_collapsed':sum(a==b for a,b in zip(ids,duplicate_ids)),'abandoned_leases_recovered':sum(r['attempts']==2 for r in rows),'stale_completion_attempts_rejected':stale_rejected,'review_gated':len(reviews),'expected_review_gated':expected_review,'correct_results':correct,'unique_completion_events':committed,'finalized':sum(r['state']=='done' for r in rows),'worker_completion_counts':counts,'elapsed_seconds':round(elapsed,4),'throughput_tasks_per_second':round(n/elapsed,2)}
        assert len(rows)==n and report['finalized']==n and correct==n and committed==n and stale_rejected==abandoned and report['abandoned_leases_recovered']==abandoned and len(reviews)==expected_review and report['duplicate_submissions_collapsed']==n
        return report
if __name__=='__main__': print(json.dumps(run(),indent=2))
