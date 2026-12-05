"""Verify that the editable distribution has no activation lifecycle."""
import http.client
import json
import sys
import tempfile
import subprocess
import bootstrap
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
APP=Path(__file__).parent
ROOT=APP.parents[1]
sys.path[:0]=[str(APP),str(ROOT/'work'),str(ROOT/'work/mumu')]
from bridge_server import Bridge,make_handler
from build_bundle import stage_python_app

class PlaintextDistributionTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(dir=ROOT/'temp')
        self.data=Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def test_new_state_has_no_activation_or_expiration_fields(self):
        bridge=Bridge(ROOT,self.data,APP)
        fields={'auth_required','auth_remaining_days','auth_expires_utc','auth_reason'}
        self.assertTrue(fields.isdisjoint(bridge.snapshot()))
        self.assertFalse((self.data/'auth-state.dat').exists())

    def test_start_reaches_engine_without_activation_state(self):
        bridge=Bridge(ROOT,self.data,APP)
        entered=threading.Event()
        class Runner:
            start_requested=False
            motion=None
            def __init__(self,*args,**kwargs):pass
            def run(self):entered.set()
        with patch.object(bridge,'environment',return_value={}),patch('runner_engine.Runner',Runner):
            self.assertTrue(bridge.start()['started'])
            bridge.thread.join(timeout=5)
        self.assertTrue(entered.is_set())
        self.assertFalse((self.data/'auth-state.dat').exists())

    def test_activation_endpoint_is_absent(self):
        bridge=Bridge(ROOT,self.data,APP)
        server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(bridge))
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            connection=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
            connection.request('POST','/unlock','{}',{'X-Xbud-Token':bridge.token})
            response=connection.getresponse()
            self.assertEqual(response.status,404)
            response.read()
            connection.close()
        finally:
            server.shutdown()
            server.server_close()

    def test_business_modules_are_staged_as_editable_source(self):
        target=self.data/'app'
        target.mkdir()
        names=stage_python_app(target)
        self.assertTrue(names)
        self.assertTrue(all(name.endswith('.py') for name in names))
        self.assertEqual(sorted(p.name for p in target.iterdir()),sorted(names))
        for name in names:
            compile((target/name).read_text(encoding='utf8'),name,'exec')
        self.assertFalse((target/'auth_core.py').exists())
        self.assertFalse((target/'app.pyz').exists())

class BridgeUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(dir=ROOT/'temp')
        self.data=Path(self.temporary.name)
        (self.data/'connection.json').write_text(json.dumps({'token':'local-test'}),encoding='utf8')

    def tearDown(self):
        self.temporary.cleanup()

    def process_row(self,pid=123):
        exe=ROOT/'Runner/1.3.8/runtime/pythonw.exe'
        args=[str(exe),'-B','-m','bridge_server','--root',str(ROOT),'--data',str(self.data),'--port',str(bootstrap.PORT)]
        return {'ProcessId':pid,'ExecutablePath':str(exe),'CommandLine':subprocess.list2cmdline(args)}

    def test_health_requires_expected_version(self):
        with patch.object(bootstrap,'bridge_request',return_value={'app':'xbud-local-bridge','version':'1.3.8'}):
            self.assertTrue(bootstrap.health())
            self.assertFalse(bootstrap.health(bootstrap.APP_VERSION))

    def test_process_lookup_ignores_stale_pid_file(self):
        (self.data/'bridge.pid').write_text('9999')
        with patch.object(bootstrap,'command',return_value=json.dumps([self.process_row()])):
            self.assertEqual(bootstrap.bridge_process(ROOT,self.data),123)

    def test_process_lookup_rejects_another_data_directory(self):
        row=self.process_row()
        row['CommandLine']=row['CommandLine'].replace(str(self.data),str(self.data/'other'))
        with patch.object(bootstrap,'command',return_value=json.dumps([row])):
            with self.assertRaises(RuntimeError):bootstrap.bridge_process(ROOT,self.data)

    def test_process_lookup_rejects_ambiguous_processes(self):
        with patch.object(bootstrap,'command',return_value=json.dumps([self.process_row(),self.process_row(456)])):
            with self.assertRaises(RuntimeError):bootstrap.bridge_process(ROOT,self.data)

    def test_active_task_is_never_terminated(self):
        with patch.object(bootstrap,'health',side_effect=[False,True]),patch.object(bootstrap,'bridge_request',return_value={'phase':'running','can_select_campus':False}),patch.object(bootstrap.os,'kill') as kill,patch.object(bootstrap.subprocess,'Popen') as launch:
            with self.assertRaises(RuntimeError):bootstrap.start_bridge(ROOT,self.data,ROOT/'MuMu')
            kill.assert_not_called()
            launch.assert_not_called()

    def test_still_running_old_version_is_not_success(self):
        with patch.object(bootstrap,'health',side_effect=lambda expected_version=None:expected_version is None),patch.object(bootstrap,'assert_bridge_idle'),patch.object(bootstrap,'bridge_process',return_value=123),patch.object(bootstrap.os,'kill'),patch.object(bootstrap.time,'sleep'),patch.object(bootstrap.subprocess,'Popen') as launch:
            with self.assertRaises(RuntimeError):bootstrap.start_bridge(ROOT,self.data,ROOT/'MuMu')
            launch.assert_not_called()

    def test_inactive_upgrade_kills_verified_process_and_checks_version(self):
        (self.data/'bridge.pid').write_text('9999')
        with patch.object(bootstrap,'health',side_effect=[False,True,False,False,True]) as health,patch.object(bootstrap,'bridge_request',return_value={'phase':'needs_review','can_select_campus':True}),patch.object(bootstrap,'command',return_value=json.dumps([self.process_row()])),patch.object(bootstrap.os,'kill') as kill,patch.object(bootstrap.subprocess,'Popen'):
            bootstrap.start_bridge(ROOT,self.data,ROOT/'MuMu')
            kill.assert_called_once_with(123,bootstrap.signal.SIGTERM)
            self.assertEqual(health.call_args.args,(bootstrap.APP_VERSION,))

    def test_new_process_cannot_succeed_with_wrong_version(self):
        with patch.object(bootstrap,'health',return_value=False),patch.object(bootstrap.subprocess,'Popen') as launch,patch.object(bootstrap.time,'sleep'):
            launch.return_value.poll.return_value=None
            with self.assertRaises(RuntimeError):bootstrap.start_bridge(ROOT,self.data,ROOT/'MuMu')

if __name__=='__main__':
    unittest.main()
