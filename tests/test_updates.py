"""CyInstaller host lifecycle: process contract, errors and serial operations."""
import json,os,tempfile,threading,unittest,shutil,subprocess
from pathlib import Path
from unittest.mock import Mock,patch
from cyai.updates import CyInstaller,APP_ID

class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.root=Path(self.temporary.name)
        engine=self.root/'_cyinstall';engine.mkdir()
        for name in ['cyinstall.exe','cyinstall-ui.exe'] if os.name=='nt' else ['cyinstall','cyinstall-ui']:(engine/name).write_bytes(b'fixture')
        (engine/'cyinstaller.json').write_text(json.dumps({'app':{'id':APP_ID}}),'utf-8')
        (engine/'app-install.json').write_text('{}','utf-8')
        self.client=CyInstaller(self.root,development=False)
    def tearDown(self):self.client.close();self.temporary.cleanup()
    def completed(self,code=0,status='ok'):
        return Mock(returncode=code,stdout='progress message\n'+json.dumps({'type':'progress'})+'\n'+json.dumps({'type':'result','code':code,'status':status,'message':'Engine result'})+'\n',stderr='')
    def test_manual_and_automatic_checks_use_installed_engine_and_json_results(self):
        with patch.object(self.client,'execute',return_value=self.completed(100,'update_available')) as run:
            self.client.check();self.client.future.result()
            self.assertEqual(self.client.last['code'],100)
            self.assertEqual(run.call_args.args[0],[str(self.client.engine),'--json','--lang','en','check'])
            self.client.check(automatic=True);self.client.future.result()
            self.assertEqual(run.call_args.args[0][-1],'--auto')
            self.assertEqual(run.call_args.kwargs['cwd'],self.client.engine.parent)
    def test_a_failed_or_missing_result_is_never_reported_as_up_to_date(self):
        for completed in [self.completed(6,'error'),Mock(returncode=0,stdout='not a result',stderr='')]:
            with self.subTest(code=completed.returncode),patch.object(self.client,'execute',return_value=completed):
                self.client.check()
                with self.assertRaises(RuntimeError):self.client.future.result()
                self.assertEqual(self.client.last['status'],'failed')
    def test_development_disables_auto_check_and_missing_receipt_needs_setup(self):
        self.client.development=True
        with patch.object(self.client,'execute') as run:self.client.check(automatic=True);run.assert_not_called()
        (self.root/'_cyinstall/app-install.json').unlink()
        self.client.development=False
        (self.root/'installation.json').write_text('{"current":"versions/old"}','utf-8')
        self.assertEqual(self.client.status()['state'],'setup_required')
        with self.assertRaises(RuntimeError):self.client.show_window()
    def test_opening_the_window_does_not_exit_the_application(self):
        child=Mock();child.poll.return_value=None
        with patch('cyai.updates.subprocess.Popen',return_value=child) as start:
            result=self.client.show_window()
            self.assertTrue(result['window_open'])
            self.assertEqual(start.call_args.args[0],[str(self.client.ui),'update','ui','--wait-pid',str(os.getpid()),'--relaunch'])
            child.terminate.assert_not_called()
    def test_startup_103_uses_the_rollback_window_and_healthy_start_confirms(self):
        child=Mock();child.poll.return_value=None
        with patch.object(self.client,'execute',return_value=self.completed(103,'rollback_suggested')),patch('cyai.updates.subprocess.Popen',return_value=child) as start:
            self.assertFalse(self.client.startup())
            self.assertEqual(start.call_args.args[0][1],'startup')
        self.client.window=None
        with patch.object(self.client,'execute',return_value=self.completed()) as run:
            self.client.ready();self.client.future.result()
            self.assertEqual([call.args[0][4] for call in run.call_args_list],['confirm','check'])
    def test_concurrent_update_operations_are_refused(self):
        entered=threading.Event();release=threading.Event()
        def running(*args,**kwargs):entered.set();release.wait(5);return self.completed()
        with patch.object(self.client,'execute',side_effect=running):
            self.client.check();self.assertTrue(entered.wait(2))
            try:
                with self.assertRaises(RuntimeError):self.client.check()
                with self.assertRaises(RuntimeError):self.client.show_window()
            finally:release.set();self.client.future.result()
    def test_other_application_identity_is_not_adopted(self):
        (self.root/'_cyinstall/cyinstaller.json').write_text(json.dumps({'app':{'id':'other.app'}}),'utf-8')
        self.assertFalse(self.client.status()['managed'])

class ShutdownGuardTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node.js is required for the UI close guard')
    def test_open_editors_and_unsaved_method_are_not_discarded(self):
        script="""const vm=require('node:vm'),fs=require('node:fs');
const source=fs.readFileSync(process.argv[1],'utf8');const results=[];
for(const [open,dirty] of [[false,false],[true,false],[false,true]]){
 let drafts=0;const context={window:{},document:{querySelector:()=>open?{}:null},methodEditor:{dirty},rememberDraft:()=>drafts++,toast:()=>{},ui:s=>s};
 vm.runInNewContext(source,context);results.push([context.window.prepareForApplicationClose(),drafts]);
}process.stdout.write(JSON.stringify(results));"""
        file=Path(__file__).resolve().parents[1]/'cyai/web/app-lifecycle.js'
        result=subprocess.run([shutil.which('node'),'-e',script,str(file)],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(result.stdout),[[True,1],[False,1],[False,1]])

if __name__=='__main__':unittest.main()