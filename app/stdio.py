"""MCP stdio client bridge. Forwards to the exact same protected loopback service."""
import functools,sys
from app import agent,views
from app.store import pack,PG
if PG:from app import history,knowledge
from mcp.server.fastmcp import FastMCP

bridge=FastMCP('XunAeroTunnel')
def forward(name,operation):
    @functools.wraps(operation)
    async def invoke(**arguments):
        async with agent.client() as session:
            reply=await session.call_tool(name,arguments)
            if reply.isError:raise ValueError(reply.content[0].text)
            return reply.structuredContent
    return invoke
for key,op in agent.OPS.items():
    bridge.add_tool(forward(key,op),name=key,description=op.__doc__,structured_output=True)

async def read(uri):
    async with agent.client() as session:
        return (await session.read_resource(uri)).contents[0].text
@bridge.resource('aero://runs/{run_id}/summary')
async def summary(run_id:str)->str:return await read('aero://runs/'+run_id+'/summary')
@bridge.resource('aero://runs/{run_id}/streamlines')
async def tracks(run_id:str)->str:return await read('aero://runs/'+run_id+'/streamlines')
@bridge.resource('aero://comparisons/{comparison_id}/table')
async def table(comparison_id:str)->str:return await read('aero://comparisons/'+comparison_id+'/table')
if __name__=='__main__':bridge.run(transport='stdio')
