"""Regressions for selected Android users and per-instance state."""
import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from http.server import ThreadingHTTPServer

APP = Path(__file__).parent
ROOT = APP.parents[1]
sys.path[:0] = [str(APP), str(ROOT / 'work/mumu')]
from bridge_server import Bridge, make_handler
from campus_profiles import matches_record
from mumu_bridge import MuMu, android_users, has_running_record

USERS = "UserInfo{0:Owner:4c13} serialNo=0\nUserInfo{10:Clone:1030} serialNo=27\nUserInfo{11:Clone:1030} serialNo=31"
INSTANCES = [
    {'user_id': 0, 'serial': 0, 'name': '小步点（主版）'},
    {'user_id': 10, 'serial': 27, 'name': '小步点（分身 · 编号 27）'},
    {'user_id': 11, 'serial': 31, 'name': '小步点（分身 · 编号 31）'},
]

class DeviceIsolationTests(unittest.TestCase):
    def test_no_fallback_to_unrelated_device_or_shared_server_reset(self):
        m = MuMu()
        m._adb_devices = Mock(return_value={'emulator-5594':'device','USB123':'device','127.0.0.1:16416':'device'})
        m._mumu_instances = Mock(return_value=[])
        m._is_online = Mock(return_value=False)
        m._restart_adb = Mock()
        m._connect_serial = Mock(side_effect=lambda serial, devices: serial != '127.0.0.1:16384')
        with self.assertRaises(RuntimeError):
            m.ensure_connected()
        m._restart_adb.assert_not_called()
        self.assertEqual(m.serial, '127.0.0.1:16384')

    def test_retry_uses_mumu_after_delayed_start(self):
        m = MuMu()
        m._adb_devices = Mock(return_value={'emulator-5594':'device'})
        m._mumu_instances = Mock(return_value=[])
        m._is_online = Mock(return_value=False)
        m._connect_serial = Mock(side_effect=[False, True])
        self.assertEqual(m.ensure_connected(), '127.0.0.1:16384')

class InstanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'temp')
        self.data = Path(self.temp.name)
        (self.data / 'selected-campus.json').write_text(json.dumps({'campus_id': 'shgs-jiading'}))
        self.bridge = Bridge(ROOT, self.data, APP)

    def tearDown(self):
        if self.bridge.thread:
            self.bridge.thread.join(timeout=5)
        self.temp.cleanup()

    def resolve(self, serial):
        item = next((row for row in INSTANCES if row['serial'] == serial), None)
        if item is None:
            raise ValueError('instance missing')
        return item

    def test_android_user_id_is_not_assumed_to_equal_serial(self):
        self.assertEqual(android_users(USERS)[1], {'user_id': 10, 'serial': 27})

    def test_discovery_includes_main_and_multiple_clones(self):
        m = MuMu()
        def adb(*args, **kwargs):
            return USERS.encode() if args == ('shell', 'dumpsys', 'user') else b'run.xbud.android/.mvp.ui.other.SplashActivity'
        with patch.object(m, 'ensure_connected'), patch.object(m, 'adb', side_effect=adb):
            self.assertEqual(m.app_instances(), INSTANCES)

    def test_launch_reader_and_permissions_use_selected_android_user(self):
        m = MuMu();m.android_user = 10
        calls = [
            ('shell', 'am', 'start', '-n', 'run.xbud.android/.mvp.ui.other.SplashActivity'),
            ('shell', 'am', 'instrument', '-w', 'local.xbud.uireader/.Reader'),
            ('shell', 'pm', 'grant', 'run.xbud.android', 'android.permission.ACTIVITY_RECOGNITION'),
            ('shell', 'pm', 'path', 'local.xbud.uireader'),
        ]
        with patch.object(m, '_run', return_value=b'') as run:
            for args in calls:
                m.adb(*args)
                command = run.call_args.args[0]
                index = command.index('--user')
                self.assertEqual(command[index + 1], '10')

    def test_main_launch_explicitly_targets_main_user(self):
        m = MuMu()
        with patch.object(m, '_run', return_value=b'') as run:
            m.adb('shell','am','start','-n','run.xbud.android/.mvp.ui.other.SplashActivity')
            command = run.call_args.args[0]
            self.assertEqual(command[command.index('--user')+1], '0')

    def test_foreground_of_other_user_is_not_treated_as_selected(self):
        m = MuMu();m.android_user = 10
        dump = b'topResumedActivity=ActivityRecord{abc u0 run.xbud.android/.mvp.ui.other.MainActivity t1}'
        with patch.object(m, 'adb', return_value=dump):
            self.assertNotEqual(m.activity(), 'run.xbud.android/.mvp.ui.other.MainActivity')

    def test_unselected_users_record_does_not_block_selected_clone(self):
        m = MuMu();m.android_user = 10
        dump = b'ActivityRecord{abc u0 run.xbud.android/.mvp.ui.sport.run.RunAdvancedActivity t1}'
        with patch.object(m, 'adb', return_value=dump):
            self.assertFalse(has_running_record(m))
            m.android_user = 0
            self.assertTrue(has_running_record(m))

    def test_serial_resolves_to_correct_user_and_deleted_clone_is_rejected(self):
        m = MuMu()
        with patch.object(m, 'app_instances', return_value=INSTANCES):
            self.assertEqual(m.resolve_instance(27)['user_id'],10)
            for serial in (10, -1, '../other', True):
                with self.subTest(serial=serial), self.assertRaises(ValueError):
                    m.resolve_instance(serial)

    def test_records_and_paused_progress_stay_with_each_instance(self):
        b = self.bridge
        with patch.object(b.m, 'resolve_instance', side_effect=self.resolve):
            b.select_instance(27)
            self.assertEqual(b.m.android_user,10)
            self.assertEqual(b.record_data, self.data / 'instances/27')
            b.update(phase='paused', action='open-app', passed=2, metrics={'distance_km':.3})
            first = b.record_data / 'state.json'
            saved = first.read_bytes()
            b.select_instance(31)
            self.assertIsNone(b.snapshot()['metrics'])
            b.update(detail='other clone')
            self.assertEqual(first.read_bytes(), saved)
            b.select_instance(27)
            self.assertEqual(b.snapshot()['passed'],2)
            self.assertTrue(b.can_resume())
            b.select_instance(0)
            self.assertEqual(b.record_data,self.data)

    def test_saved_selection_survives_backend_restart(self):
        with patch.object(self.bridge.m,'resolve_instance',side_effect=self.resolve):
            self.bridge.select_instance(27)
            self.bridge.update(phase='paused', action='open-app', metrics={'distance_km':.3})
        restored = Bridge(ROOT, self.data, APP)
        self.assertEqual(restored.instance_serial,27)
        self.assertEqual(restored.m.android_user,10)
        self.assertEqual(restored.campus_id,'shgs-jiading')
        self.assertTrue(restored.can_resume())

    def test_record_from_another_instance_is_not_resumable(self):
        profile = {**self.bridge.profile, 'instance_serial':27}
        self.assertFalse(matches_record({'campus_id':profile['campus_id']},profile))
        self.assertTrue(matches_record({'campus_id':profile['campus_id'],'instance_serial':27},profile))

    def test_unknown_selection_does_not_change_saved_instance(self):
        b = self.bridge
        with patch.object(b.m,'resolve_instance',side_effect=ValueError('missing')):
            with self.assertRaises(ValueError):b.select_instance(99)
        self.assertEqual(b.instance_serial,0)
        self.assertFalse((self.data/'selected-instance.json').exists())

    def test_switch_during_running_task_is_blocked(self):
        b = self.bridge
        b.thread = Mock();b.thread.is_alive.return_value = True
        with patch.object(b.m,'resolve_instance') as resolve:
            with self.assertRaises(ValueError):b.select_instance(27)
            resolve.assert_not_called()
        b.thread = None

    def test_reopening_helper_during_a_run_keeps_existing_task(self):
        b = self.bridge
        b.thread = Mock();b.thread.is_alive.return_value = True
        with patch.object(b.m, 'resolve_instance') as resolve:
            result = b.start(automatic=True, instance_serial=27)
            self.assertEqual(result, {'started': False, 'reason': 'busy'})
            self.assertEqual(b.instance_serial,0)
            resolve.assert_not_called()
        b.thread = None

    def test_authenticated_start_reaches_engine_with_selected_user(self):
        b = self.bridge;entered=[]
        class Runner:
            def __init__(self,app,data,update,cancel,campus_id,mumu=None):
                self.start_requested=False;self.motion=None;self.device=mumu;self.data=data
            def run(self):
                entered.append((self.device.android_user,self.device.user_serial,self.data))
        server = ThreadingHTTPServer(('127.0.0.1',0),make_handler(b))
        thread = threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with patch.object(b.m,'resolve_instance',side_effect=self.resolve), patch.object(b,'environment',return_value={}), patch('runner_engine.Runner',Runner):
                c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                c.request('POST','/start',json.dumps({'instance_serial':27}),{'X-Xbud-Token':b.token})
                response=c.getresponse();self.assertEqual(response.status,200)
                self.assertTrue(json.loads(response.read())['started']);c.close();b.thread.join(timeout=5)
            self.assertEqual(entered,[(10,27,self.data/'instances/27')])
        finally:
            server.shutdown();server.server_close()

class MapOverlayTests(unittest.TestCase):
    def test_completed_map_ignores_ad_window_and_yellow_ad_text(self):
        from PIL import Image
        from vision_runner import info_windows, read_checkpoint
        from campus_vision import passed_markers
        from campus_profiles import load_profile
        profile=load_profile(APP,'shgs-jiading')
        with tempfile.TemporaryDirectory(dir=ROOT/'temp') as folder:
            for name in ('completed-map-ad.png','completed-map-ad-zoom.png'):
                with self.subTest(frame=name):
                    image=Image.open(APP/'assets/evidence'/name)
                    self.assertEqual(info_windows(image),[])
                    self.assertEqual(len(passed_markers(image)),5)
                    result=read_checkpoint(image,None,profile,folder)
                    self.assertTrue(result['all_passed'])
                    self.assertEqual(result['passed'],5)

    def test_real_target_window_still_blocks_completion_with_ad_present(self):
        from PIL import Image
        from vision_runner import info_windows, read_checkpoint
        from campus_profiles import load_profile
        image=Image.open(APP/'assets/evidence/target-map-ad.png')
        self.assertEqual(len(info_windows(image)),1)
        ocr=Mock();ocr.read.return_value={'text':'下一个点位：5号点\n操场2'}
        with tempfile.TemporaryDirectory(dir=ROOT/'temp') as folder:
            result=read_checkpoint(image,ocr,load_profile(APP,'shgs-jiading'),folder)
        self.assertFalse(result['all_passed'])
        self.assertEqual(result['observed_name'],'操场2')

    def test_clipped_neutral_target_window_is_not_treated_as_completed(self):
        from PIL import Image,ImageDraw
        from vision_runner import read_checkpoint
        from campus_profiles import load_profile
        image=Image.new('RGB',(900,1600),'white')
        ImageDraw.Draw(image).rectangle((820,550,930,630),fill=(49,52,57))
        with tempfile.TemporaryDirectory(dir=ROOT/'temp') as folder,patch('vision_runner.passed_markers',return_value=[{}]*5):
            result=read_checkpoint(image,None,load_profile(APP,'shgs-jiading'),folder)
        self.assertFalse(result['all_passed'])
        self.assertEqual(result['reason'],'target_window_unreadable')

    def test_active_context_restores_progress_after_interrupted_environment_check(self):
        from datetime import datetime
        with tempfile.TemporaryDirectory(dir=ROOT/'temp') as folder:
            data=Path(folder)
            (data/'selected-campus.json').write_text(json.dumps({'campus_id':'shgs-jiading'}))
            record={'date':datetime.now().date().isoformat(),'campus_id':'shgs-jiading','metrics':{'distance_km':.4,'elapsed':'00:02:40'},'passed':7}
            (data/'active-run.json').write_text(json.dumps(record))
            (data/'state.json').write_text(json.dumps({'phase':'checking','action':'open-app'}))
            bridge=Bridge(ROOT,data,APP)
            self.assertTrue(bridge.can_resume())
            self.assertEqual(bridge.snapshot()['metrics']['distance_km'],.4)
            self.assertEqual(bridge.snapshot()['passed'],5)

class FinishNavigationTests(unittest.TestCase):
    def test_finish_returns_to_selected_app_when_android_returns_to_helper(self):
        from runner_engine import Runner,HOME
        class Device:
            android_user=10
            user_serial=10
            def __init__(self):self.home=False;self.commands=[];self.counter=6
            def activity(self):return HOME if self.home else 'local.xbud.runner/.MainActivity'
            def adb(self,*args,**kwargs):
                self.commands.append(args)
                if args[:3]==('shell','am','start'):self.home=True
                return b''
            def read_ui(self,full=False):
                value=self.counter;self.counter=7
                return {'package':'run.xbud.android','nodes':[{'id':'tvDistance','text':str(value)}]}
            def screenshot(self,path=None):
                from PIL import Image
                image=Image.new('RGB',(900,1600),'white')
                if path:image.save(path)
                return image
        with tempfile.TemporaryDirectory(dir=ROOT/'temp') as folder:
            data=Path(folder);device=Device();events=[]
            runner=Runner(APP,data,lambda **value:events.append(value),threading.Event(),mumu=device)
            runner.before_count=6;runner.wait=lambda seconds:None
            (data/'active-run.json').write_text('{}');(data/'pending-result.json').write_text('{}')
            runner.confirm_saved_result({'distance_km':1.12,'elapsed':'00:06:46','pace_min':6,'cadence':59})
            result=json.loads((data/'last-result.json').read_text(encoding='utf8'))
            self.assertEqual(result['count_before'],6);self.assertEqual(result['count_after'],7)
            self.assertEqual(result['instance_serial'],10)
            self.assertFalse((data/'pending-result.json').exists())
            self.assertFalse((data/'active-run.json').exists())
            self.assertEqual(events[-1]['phase'],'completed')
            self.assertEqual(len(device.commands),1)
            self.assertIn('0x10008000',device.commands[0])

class StartupOverlayTests(unittest.TestCase):
    def test_visible_close_cross_is_detected_without_view_ids(self):
        from PIL import Image, ImageDraw
        from vision_runner import ad_close_button
        image=Image.new('RGB',(900,1600),'#777777')
        draw=ImageDraw.Draw(image)
        draw.ellipse((858,553,894,589),fill='#222222')
        draw.line((870,565,882,577),fill='#aaaaaa')
        draw.line((882,565,870,577),fill='#aaaaaa')
        self.assertEqual(ad_close_button(image),(876,571))
        smaller=image.resize((720,1280))
        found=ad_close_button(smaller)
        self.assertIsNotNone(found)
        self.assertLess(abs(found[0]-876*.8),2)
        self.assertLess(abs(found[1]-571*.8),2)

    def test_no_close_cross_produces_no_screen_tap(self):
        from PIL import Image
        from vision_runner import ad_close_button
        self.assertIsNone(ad_close_button(Image.new('RGB',(900,1600),'white')))

    def test_ad_is_dismissed_and_delayed_home_counter_is_read_before_start(self):
        from PIL import Image
        from runner_engine import Runner, HOME, PREP, ACTIVE
        class Device:
            android_user=10
            user_serial=10
            def __init__(self):
                self.stage='home';self.first=True;self.back=False
            def activity(self):
                return {'home':HOME,'prep':PREP,'active':ACTIVE,'ad':'run.xbud.android/com.byazt.qde.Stub_Standard_Portrait_Activity'}[self.stage]
            def adb(self,*args,**kwargs):
                if args==('get-state',):return b'device'
                if args==('shell','input','keyevent','4'):
                    self.back=True;self.stage='home'
                if args[:3]==('shell','input','tap'):
                    if self.stage=='home':self.stage='prep'
                    elif self.stage=='prep' and int(args[-1])>1000:self.stage='active'
                return b''
            def read_ui(self,full=False):
                if self.stage=='home' and self.first:
                    self.first=False;self.stage='ad'
                    return {'package':'run.xbud.android','nodes':[]}
                nodes=[]
                if self.stage=='home':nodes=[{'id':'tvDistance','text':'7'},{'id':'btnMiddle','bounds':[400,1400,500,1500]}]
                if self.stage=='prep':nodes=[{'text':'学分跑','bounds':[300,40,500,80]},{'id':'btnStart','bounds':[300,1300,600,1400]}]
                return {'package':'run.xbud.android','nodes':nodes}
            def grant_permissions(self,*args):pass
            def screen_size(self):return (900,1600)
            def location(self,point):pass
            def wait_gps(self,point):pass
            def screenshot(self,path=None):
                result=Image.new('RGB',(900,1600),'white')
                if path:result.save(path)
                return result
        with tempfile.TemporaryDirectory(dir=ROOT/'temp') as folder:
            device=Device()
            runner=Runner(APP,folder,lambda **value:None,threading.Event(),mumu=device)
            runner.wait=lambda seconds:None
            frame={'name':'西3号点','observed_name':'西3号点','all_passed':False,'passed':0,'reason':'known'}
            with patch('runner_engine.read_checkpoint',return_value=frame),patch('runner_engine.OCR'):
                runner.prepare()
            self.assertTrue(device.back)
            self.assertEqual(runner.before_count,7)
            self.assertTrue(runner.started)
            self.assertEqual(device.stage,'active')
            saved=json.loads((Path(folder)/'active-run.json').read_text(encoding='utf8'))
            self.assertEqual(saved['instance_serial'],10)

if __name__=='__main__':
    unittest.main()
