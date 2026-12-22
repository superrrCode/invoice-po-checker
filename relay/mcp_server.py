"""Local MCP adapter. Reviewer operations deliberately absent."""
import sys
from mcp.server.fastmcp import FastMCP
from relay import Queue
server=FastMCP('Relay')
queue=Queue(sys.argv[1] if len(sys.argv)>1 else 'relay.db')
@server.tool()
def submit_task(key:str,payload:dict,requires_review:bool=True)->dict:
    """Queue a task using a stable idempotency key; review defaults to required."""
    return {'id':queue.submit(key,payload,review=requires_review)}
@server.tool()
def claim_task(worker:str,lease_seconds:int=30)->dict:
    """Claim one available task; empty object means no work."""
    return queue.claim(worker,lease_seconds) or {}
@server.tool()
def finish_task(task_id:int,token:str,result:dict)->dict:
    """Record a result using the current lease token; does not perform external actions."""
    queue.finish(task_id,token,result)
    return {'recorded':True}
@server.tool()
def heartbeat_task(task_id:int,token:str,lease_seconds:int=30)->dict:
    """Extend the lease while still working on a task."""
    return {'lease_until':queue.heartbeat(task_id,token,lease_seconds)}
@server.tool()
def fail_task(task_id:int,token:str,error:str,retry:bool=True)->dict:
    """Report a failed attempt; the task is retried while attempts remain."""
    return {'state':queue.fail(task_id,token,error,retry)}
@server.tool()
def list_tasks()->list[dict]:
    """Inspect queue state, excluding lease credentials."""
    return queue.list()
if __name__=='__main__':server.run()
