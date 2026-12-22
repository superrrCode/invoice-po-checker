"""Explicit local reviewer interface, never exposed as an agent tool."""
import argparse,json
from relay import Queue
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('database')
    p.add_argument('action',choices=['list','approve','reject','audit'])
    p.add_argument('id',type=int,nargs='?')
    a=p.parse_args(); q=Queue(a.database)
    if a.action=='list': print(json.dumps(q.list(),indent=2))
    elif a.id is None: p.error('task id required')
    elif a.action=='audit': print(json.dumps(q.events(a.id),indent=2))
    else: q.review(a.id,a.action=='approve')
