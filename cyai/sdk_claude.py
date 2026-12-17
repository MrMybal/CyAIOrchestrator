"""Claude Code protocol and permission hooks over CyMCPSDK Process."""
import asyncio
import json
import os
import queue
import subprocess

from .connectors import spawn


def client_for(options):
    from claude_agent_sdk import ClaudeSDKClient
    return ClaudeSDKClient(options=options, transport=ClaudeTransport(options))


class ClaudeTransport:
    def __init__(self,options):
        self.options = options
        self.proc = None
        self.lock = asyncio.Lock()

    async def connect(self):
        # Use the pinned Agent SDK's command serialization only. Its default
        # transport would spawn a second subprocess and bypass the SDK bridge.
        from claude_agent_sdk import __version__
        from claude_agent_sdk.client import _configure_can_use_tool
        from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport
        options = _configure_can_use_tool(self.options)
        command = SubprocessCLITransport(prompt='', options=options)._build_command()
        root = str(options.cwd or os.getcwd())
        env = {**options.env,'CLAUDE_CODE_ENTRYPOINT':'sdk-py','CLAUDE_AGENT_SDK_VERSION':__version__,
               'CLAUDECODE':'','PWD':root}
        self.proc = spawn(command,root,env)
        self.proc.stderr.close()

    def is_ready(self):
        return self.proc is not None and self.proc.poll() is None

    async def write(self,data):
        async with self.lock:
            await asyncio.to_thread(self.proc.stdin.write,data)

    async def end_input(self):
        async with self.lock:
            await asyncio.to_thread(self.proc.stdin.close)

    async def read_messages(self):
        proc = self.proc
        while self.proc is proc:
            try:
                line = await asyncio.to_thread(proc.stdout.lines.get,True,.15)
            except queue.Empty:
                continue
            if line is None:
                if proc.returncode:
                    raise RuntimeError(f'Claude Code a quitté avec le code {proc.returncode}.')
                return
            if line.strip():
                yield json.loads(line)

    async def close(self):
        proc,self.proc = self.proc,None
        if proc and proc.poll() is None:
            if not self.lock.locked():
                await asyncio.to_thread(proc.stdin.close)
                try:
                    await asyncio.to_thread(proc.wait,1)
                    return
                except subprocess.TimeoutExpired:
                    pass
            await asyncio.to_thread(proc.terminate)
