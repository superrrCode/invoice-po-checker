import json, asyncio, tempfile, pathlib, sys, unittest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from relay import Queue
class MCPTest(unittest.TestCase):
    def test_two_clients_share_queue_and_cannot_approve(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as d:
                p=str(pathlib.Path(d)/'queue.db')
                args=StdioServerParameters(command=sys.executable,args=[str(pathlib.Path(__file__).with_name('mcp_server.py')),p])
                async with stdio_client(args) as (r,w):
                    async with ClientSession(r,w) as a:
                        await a.initialize()
                        names={x.name for x in (await a.list_tools()).tools}
                        self.assertNotIn('review',names)
                        self.assertIn('submit_task',names)
                        result=await a.call_tool('submit_task',{'key':'one','payload':{'number':2},'requires_review':True})
                        self.assertFalse(result.isError)
                async with stdio_client(args) as (r,w):
                    async with ClientSession(r,w) as b:
                        await b.initialize()
                        result=await b.call_tool('claim_task',{'worker':'client-b'})
                        self.assertFalse(result.isError)
                        data=result.structuredContent or json.loads(result.content[0].text)
                        if 'result' in data: data=data['result']
                        self.assertEqual(data['payload'],{'number':2})
                        result=await b.call_tool('finish_task',{'task_id':data['id'],'token':data['token'],'result':{'answer':4}})
                        self.assertFalse(result.isError)
                q=Queue(p)
                self.assertEqual(q.list()[0]['state'],'review')
                q.review(q.list()[0]['id'],True)
                self.assertEqual(q.list()[0]['state'],'done')
        asyncio.run(scenario())
