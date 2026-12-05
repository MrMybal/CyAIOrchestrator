"""One CyInstaller process adapter for desktop, HTTP controls, tray and CLI."""
import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

APP_ID='mrmybal.cyaiorchestrator'
RELEASES='https://github.com/MrMybal/CyAIOrchestrator/releases'

class CyInstaller:
    def __init__(self,installation_root=None,development=None):
        self.root=Path(installation_root or Path(sys.executable).parent).resolve()
        self.development=not getattr(sys,'frozen',False) if development is None else development
        self.engine=self.root/'_cyinstall'/('cyinstall.exe' if os.name=='nt' else 'cyinstall')
        self.ui=self.engine.with_name('cyinstall-ui.exe' if os.name=='nt' else 'cyinstall-ui')
        self.process_lock=threading.Lock();self.process=None;self.closing=False
        self.lock=threading.Lock();self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=1,thread_name_prefix='cyinstaller')
        self.future=None;self.window=None;self.last=None;self.ready_started=False;self.notify=None;self.language='en'
    def status(self):
        manifest=self.root/'_cyinstall/cyinstaller.json'
        try:identity=json.loads(manifest.read_text('utf-8'))['app']['id']
        except (OSError,ValueError,KeyError,TypeError):identity=None
        registered=(self.root/'_cyinstall/app-install.json').is_file()
        managed=bool(identity==APP_ID and registered and self.engine.is_file() and self.ui.is_file())
        return {'managed':managed,'development':self.development,'state':'managed' if managed else 'development' if self.development else 'setup_required',
                'busy':bool(self.future and not self.future.done()),'window_open':self.window_running(),
                'result':self.last,'setup_url':RELEASES}
    def require_managed(self):
        if not self.status()['managed']:raise RuntimeError('CyInstaller setup or repair is required. Existing configuration and projects must be preserved.')
    def window_running(self):return self.window is not None and self.window.poll() is None
    def execute(self,arguments,**options):
        timeout=options.pop('timeout',90)
        options.pop('capture_output',None)
        with self.process_lock:
            if self.closing:raise RuntimeError('CyInstaller adapter is closing')
            process=subprocess.Popen(arguments,stdout=subprocess.PIPE,stderr=subprocess.PIPE,**options)
            self.process=process
        try:
            stdout,stderr=process.communicate(timeout=timeout)
            return subprocess.CompletedProcess(arguments,process.returncode,stdout,stderr)
        except subprocess.TimeoutExpired:
            process.kill();process.communicate()
            raise RuntimeError('CyInstaller request timed out; retry the check')
        finally:
            with self.process_lock:
                if self.process is process:self.process=None

    def run(self,command,*arguments):
        self.require_managed()
        completed=self.execute([str(self.engine),'--json','--lang',self.language,command,*map(str,arguments)],cwd=self.engine.parent,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=90,
                                 creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        events=[]
        for line in completed.stdout.splitlines():
            try:event=json.loads(line)
            except ValueError:continue
            if isinstance(event,dict):events.append(event)
        result=next((e for e in reversed(events) if e.get('type')=='result'),None)
        allowed={'check':{0,100,102},'startup':{0,103},'confirm':{0},'config':{0}}
        if result is None or completed.returncode not in allowed.get(command,{0}):
            raise RuntimeError((result or {}).get('message') or completed.stderr.strip() or 'CyInstaller returned no successful result')
        return {'code':completed.returncode,'event':result}
    def submit(self,command,*arguments):
        self.require_managed()
        with self.lock:
            if self.window_running() or (self.future and not self.future.done()):raise RuntimeError('A CyInstaller operation is already running')
            self.last={'status':'running','command':command}
            def work():
                try:
                    result=self.run(command,*arguments)
                    self.last={'status':'completed','command':command,**result}
                    self.announce()
                    return result
                except Exception as error:
                    self.last={'status':'failed','command':command,'error':str(error)}
                    raise
            self.future=self.pool.submit(work)
            return self.future
    def check(self,automatic=False):
        if automatic and (self.development or not self.status()['managed']):return self.status()
        self.submit('check',*(['--auto'] if automatic else []));return self.status()
    def startup(self):
        if not self.status()['managed']:return True
        result=self.submit('startup').result(timeout=95)
        if result['code']==103:
            self.show_window(startup=True)
            return False
        return True
    def ready(self):
        if not self.status()['managed'] or self.ready_started:return
        def healthy_then_check():
            try:
                self.last={'status':'completed','command':'confirm',**self.run('confirm')}
                if not self.development:
                    self.last={'status':'completed','command':'check',**self.run('check','--auto')}
                    self.announce()
            except Exception as error:self.last={'status':'failed','error':str(error)}
        with self.lock:
            if not self.window_running() and not (self.future and not self.future.done()):
                self.ready_started=True
                self.future=self.pool.submit(healthy_then_check)
    def show_window(self,startup=False):
        self.require_managed()
        with self.lock:
            if self.window_running():return self.status()
            if self.future and not self.future.done():raise RuntimeError('A CyInstaller operation is already running')
            arguments=[str(self.ui),*(['startup'] if startup else ['update','ui']),'--wait-pid',str(os.getpid()),'--relaunch']
            self.window=subprocess.Popen(arguments,cwd=self.ui.parent,start_new_session=os.name!='nt',
                creationflags=(subprocess.DETACHED_PROCESS|subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_NO_WINDOW) if os.name=='nt' else 0)
            self.last={'status':'window_open','command':'startup' if startup else 'update'}
            return self.status()
    def announce(self):
        if self.notify and self.last and self.last.get('command')=='check' and self.last.get('code') in {100,102}:
            try:self.notify(self.last)
            except Exception:pass
    def close(self):
        with self.process_lock:
            self.closing=True
            if self.process is not None and self.process.poll() is None:self.process.terminate()
        self.pool.shutdown(wait=False,cancel_futures=True)

_client=None

def client():
    global _client
    if _client is None:_client=CyInstaller()
    return _client