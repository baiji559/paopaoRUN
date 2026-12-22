"""Loopback-only bridge for the MuMu APK. No remote shell endpoints."""
import argparse, json, os, secrets, subprocess, sys, threading, time, traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
APP = Path(__file__).resolve().parent
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
from campus_profiles import registry, load_profile, record_dir, selected_campus, matches_record

APP_VERSION = '1.3.17'


parser = argparse.ArgumentParser()
parser.add_argument('--root', default=r'E:\AndroidLab\Xiaobudian')
parser.add_argument('--data', required=True)
parser.add_argument('--mumu', default='')
parser.add_argument('--port', type=int, default=38261)


class Bridge:
    def __init__(self, root, data, app=APP, mumu_root=None, port=38261):
        self.root = Path(root)
        self.data = Path(data)
        self.app = Path(app)
        self.data.mkdir(parents=True, exist_ok=True)
        resolved_mumu = str(mumu_root or '').strip()
        if not resolved_mumu:
            cfg_file = self.data / 'config.json'
            if cfg_file.exists():
                try:
                    resolved_mumu = str(json.loads(cfg_file.read_text(encoding='utf8')).get('mumu_root', '')).strip()
                except Exception:
                    resolved_mumu = ''
        if not resolved_mumu:
            resolved_mumu = os.environ.get('XBUD_MUMU_ROOT', '').strip() or str(self.root / 'MuMu')
        self.mumu_root = Path(resolved_mumu)
        temp_dir = self.root / 'temp'
        temp_dir.mkdir(parents=True, exist_ok=True)
        os.environ.update(
            XBUD_TASK_ROOT=str(self.root),
            XBUD_LAB_DIR=str(self.data / 'core-data'),
            XBUD_MUMU_ROOT=str(self.mumu_root),
            TEMP=str(temp_dir),
            TMP=str(temp_dir),
            PYTHONIOENCODING='utf-8',
        )
        (self.data / 'core-data/validation').mkdir(parents=True, exist_ok=True)
        mumu_dir = self.app.parent / 'mumu'
        if mumu_dir.is_dir() and str(mumu_dir) not in sys.path:
            sys.path.insert(0, str(mumu_dir))
        if str(self.app) not in sys.path:
            sys.path.insert(0, str(self.app))
        from mumu_bridge import MuMu
        self.port = port
        self.m = MuMu(mumu_root=self.mumu_root)
        self.lock = threading.RLock()
        self.thread = None
        self.cancel = threading.Event()
        self.runner = None
        self._ocr = None
        self.last_client = time.monotonic()

        config = self.data / 'connection.json'
        if config.exists():
            self.token = json.loads(config.read_text(encoding='utf8'))['token']
        else:
            self.token = secrets.token_hex(24)
            config.write_text(json.dumps({'token': self.token, 'port': self.port}), encoding='utf8')
        choice_file = self.data / 'selected-instance.json'
        choice = json.loads(choice_file.read_text(encoding='utf8')) if choice_file.exists() else {}
        self.instance_serial = choice.get('serial', 0)
        if type(self.instance_serial) is not int or self.instance_serial < 0:
            raise ValueError('保存的小步点实例编号无效，请重新配置。')
        self.instance_name = choice.get('name', '小步点（主版）')
        self.m.android_user = choice.get('user_id', 0)
        self.m.user_serial = self.instance_serial
        self.instance_data = self.data if self.instance_serial == 0 else self.data / 'instances' / str(self.instance_serial)
        self.instance_data.mkdir(parents=True, exist_ok=True)
        self.campus_id = selected_campus(self.app, self.instance_data)
        self.profile = load_profile(self.app, self.campus_id)
        self.record_data = record_dir(self.instance_data, self.campus_id)
        self.profile['instance_serial'] = self.instance_serial
        self.record_data.mkdir(parents=True, exist_ok=True)
        self.state = {
            'phase': 'idle',
            'title': '等待开始',
            'detail': '环境将自动检查。',
            'progress': 0,
            'school': self.profile['school'],
            'campus_id': self.campus_id,
            'logs': [],
            'background': '电脑后台已连接',
        }
        self.previous_state = self.read_previous_state(self.record_data)
        self.load_result()
        self.load_paused_state()
        try:
            if (self.app.parent.name == APP_VERSION
                    and self.app.parent.parent.name.lower() == 'runner'
                    and self.app.parent.parent.resolve() == (self.root / 'Runner').resolve()
                    and self._has_completed_install()):
                from bootstrap import cleanup_old_versions
                threading.Thread(target=cleanup_old_versions, args=(self.root, APP_VERSION), daemon=True).start()
        except Exception:
            pass

    def _has_completed_install(self):
        try:
            report = json.loads((self.data / 'installation-result.json').read_text(encoding='utf8'))
            return bool(report.get('installed')) and str(report.get('version', '')).strip() == APP_VERSION
        except (OSError, ValueError, TypeError):
            return False

    @staticmethod
    def read_previous_state(data):
        state_file = data / 'state.json'
        try:
            if datetime.fromtimestamp(state_file.stat().st_mtime).date() == datetime.now().date():
                saved = json.loads(state_file.read_text(encoding='utf8'))
                if isinstance(saved, dict):
                    return saved
        except (ValueError, OSError):
            pass
        return None

    def load_paused_state(self):
        if (self.record_data / 'pending-result.json').exists():
            return
        saved = self.previous_state
        if saved and matches_record(saved, self.profile) and saved.get('phase') in ('error', 'paused') and saved.get('action') == 'open-app':
            self.update(**{**saved, 'passed': min(saved.get('passed', 0), self.profile['required_checkpoints'])})
            return
        context = self.record_data / 'active-run.json'
        try:
            record = json.loads(context.read_text(encoding='utf8'))
        except (OSError, ValueError):
            return
        if not matches_record(record, self.profile) or record.get('date') != datetime.now().date().isoformat() or not record.get('metrics'):
            return
        # A check or interrupted update may have replaced state.json. Keep the
        # independent continuation context; resume still checks the native app.
        self.update(phase='paused', title='上次记录已保留', detail='可以继续当前记录，开始前会核对原程序中的暂停进度。',
                    metrics=record['metrics'], passed=min(record.get('passed', 0), self.profile['required_checkpoints']),
                    action='open-app', resume_allowed=True)

    def load_result(self):
        pending = self.record_data / 'pending-result.json'
        if pending.exists():
            value = json.loads(pending.read_text(encoding='utf8'))
            self.update(
                phase='needs_review',
                title='上次记录待核对',
                detail='可打开小步点核对；也可保留待核对信息并再跑一次。',
                metrics=value.get('metrics'),
                passed=self.profile['required_checkpoints'] if value.get('status') == 'awaiting_save_confirmation' else 0,
                progress=100,
                action='open-app',
            )
            return
        f = self.record_data / 'last-result.json'
        if f.exists():
            result = json.loads(f.read_text(encoding='utf8'))
            if not matches_record(result, self.profile):
                return
            self.state['result'] = result
            if result.get('date') == datetime.now().date().isoformat():
                self.update(
                    phase='completed',
                    title='上次运行已完成',
                    detail='可点击再跑一次；有效次数以小步点实际记录为准。',
                    progress=100,
                    metrics=result.get('metrics'),
                    passed=self.profile['required_checkpoints'],
                    action='run',
                )
            else:
                self.update(
                    phase='ready',
                    title='等待开始今日任务',
                    detail='上次完成日期：' + str(result.get('date', '未知')) + '。开始前会重新检查环境。',
                    progress=0,
                    metrics=None,
                    passed=0,
                    action='run',
                )

    def update(self, **values):
        with self.lock:
            self.state.update(values)
            self.state.update(campus_id=self.campus_id, school=self.profile['school'], instance_serial=self.instance_serial)
            if self.state.get('phase') in ('paused', 'error') and self.state.get('action') == 'open-app':
                self.previous_state = json.loads(json.dumps(self.state))
            if values.get('detail'):
                self.state['logs'] = (self.state['logs'] + [datetime.now().strftime('%H:%M:%S') + ' ' + values['detail']])[-70:]
            (self.record_data / 'state.json').write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding='utf8')

    def snapshot(self):
        with self.lock:
            value = json.loads(json.dumps(self.state))
            value.update(campus_id=self.campus_id, school=self.profile['display_name'], required_checkpoints=self.profile['required_checkpoints'], profile_ready=self.profile['route_ready'], rules_summary=self.profile['rules_summary'], setup_message=self.profile.get('setup_message',''), can_select_campus=not bool(self.thread and self.thread.is_alive()))
            value['campuses'] = [{'id':e['id'], 'name':e['name'], 'ready':load_profile(self.app,e['id'])['route_ready']} for e in registry(self.app)['campuses']]
            if not self.profile['route_ready'] and value.get('phase') in ('idle','ready'):
                value.update(phase='setup_required', title='北校区路线待校准', detail=self.profile['setup_message'], progress=0)
            value.update(instance_serial=self.instance_serial, instance_name=self.instance_name, can_select_instance=not bool(self.thread and self.thread.is_alive()))
            value['can_resume'] = self.can_resume()
            value['can_rerun'] = self.state.get('phase') in ('completed', 'needs_review') and not (self.thread and self.thread.is_alive())
            return value

    def can_resume(self):
        return bool(
            self.state.get('phase') in ('paused', 'error')
            and self.state.get('action') == 'open-app'
            and self.state.get('metrics')
            and self.state.get('resume_allowed', True)
            and not (self.record_data / 'pending-result.json').exists()
            and not (self.thread and self.thread.is_alive())
        )

    def get_ocr(self):
        with self.lock:
            if self._ocr is None or getattr(self._ocr, '_closed', False):
                from vision_runner import OCR
                self._ocr = OCR(self.app / 'ocr_worker.ps1')
            return self._ocr

    def environment(self):
        if not self.m.cli_exe.exists():
            raise RuntimeError(f'未找到 MuMu 模拟器（当前路径：{self.mumu_root}），请重新运行一键部署程序选择 MuMu 目录。')
        self.m.ensure_connected()
        self.m.adb('get-state')
        instance = self.m.resolve_instance(self.instance_serial)
        self.m.android_user = instance['user_id']
        self.m.user_serial = instance['serial']
        xbud_installed = self.m.adb('shell', 'pm', 'path', 'run.xbud.android').decode('utf8', 'replace').startswith('package:')
        if not xbud_installed:
            if self.instance_serial != 0:
                raise RuntimeError('所选分身未安装小步点，请重新选择。')
            original_apk = self.app / 'assets' / 'xiaobudian.apk'
            if not original_apk.is_file():
                raise RuntimeError('未检测到小步点应用，请先在 MuMu 模拟器中下载安装小步点并登录。')
            self.update(detail='正在安装 小步点原版。')
            result = self.m.adb('install', '--user', str(self.m.android_user), '-r', str(original_apk), timeout=120).decode('utf8', 'replace')
            if 'Success' not in result:
                raise RuntimeError('安装失败：' + result[-300:])
        reader_installed = self.m.adb('shell', 'pm', 'path', 'local.xbud.uireader').decode('utf8', 'replace').startswith('package:')
        needs_reader_update = not reader_installed
        if reader_installed:
            info = self.m.adb('shell', 'dumpsys', 'package', 'local.xbud.uireader').decode('utf8', 'replace')
            needs_reader_update = 'versionCode=2 ' not in info
        if needs_reader_update:
            self.update(detail='正在安装 本地读数组件。')
            self.m.adb('shell', 'cmd', 'package', 'install-existing', '--user', str(self.m.android_user), 'local.xbud.uireader').decode('utf8', 'replace')
            reader_installed = self.m.adb('shell', 'pm', 'path', 'local.xbud.uireader').decode('utf8', 'replace').startswith('package:')
            if not (reader_installed and 'versionCode=2 ' in self.m.adb('shell', 'dumpsys', 'package', 'local.xbud.uireader').decode('utf8', 'replace')):
                result = self.m.adb('install', '--user', str(self.m.android_user), '-r', str(self.app / 'assets' / 'ui-reader.apk'), timeout=120).decode('utf8', 'replace')
                if 'Success' not in result:
                    raise RuntimeError('安装失败：' + result[-300:])
        from mumu_bridge import RUN_PERMISSIONS
        self.m.grant_permissions('run.xbud.android', RUN_PERMISSIONS)
        self.reverse(self.port)
        self.get_ocr().read(self.app / 'assets/ocr-check.png')
        return {'python': True, 'mumu': True, 'app': True, 'reader': True, 'ocr': True}

    def check(self):
        with self.lock:
            return self._check()

    def _check(self):
        from mumu_bridge import has_running_record
        if self.thread and self.thread.is_alive():
            return False

        def work():
            try:
                self.update(phase='checking', title='正在准备环境', detail='检查运行时、MuMu 和小步点组件。', progress=15)
                env = self.environment()
                self.update(environment=env, phase='ready', title='环境已就绪', detail='可以在 MuMu 内开始任务。', progress=100, action='run')
                if self.previous_state and not has_running_record(self.m):
                    self.previous_state = None
                self.load_result()
                self.load_paused_state()
            except Exception as e:
                self.update(phase='error', title='环境需要处理', detail=str(e), progress=0)

        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()
        return True

    def start(self, force=False, resume=False, automatic=False, new_attempt=False, instance_serial=None):
        with self.lock:
            if self.thread and self.thread.is_alive():
                return {'started': False, 'reason': 'busy'}
            if instance_serial is not None:
                self.select_instance(instance_serial)
            return self._start(force, resume, automatic, new_attempt)

    def _start(self, force=False, resume=False, automatic=False, new_attempt=False):
        from mumu_bridge import has_running_record
        if self.thread and self.thread.is_alive():
            return {'started': False, 'reason': 'busy'}
        if not self.profile['route_ready']:
            self.update(phase='setup_required', title='校区路线待校准', detail=self.profile.get('setup_message','请先配置当前校区路线。'), action='run')
            return {'started': False, 'reason': 'campus_setup_required'}
        if (self.record_data / 'pending-result.json').exists():
            if resume or automatic or not new_attempt:
                self.load_result()
                return {'started': False, 'reason': 'pending_result'}
            if has_running_record(self.m):
                self.update(phase='needs_review', title='原版仍有运动记录', detail='请先在小步点处理原记录，再点击再跑一次。', action='open-app')
                return {'started': False, 'reason': 'existing_record'}
            self.archive_pending()
        result = self.state.get('result')
        if automatic and not resume and self.state.get('phase') == 'completed' and result and result.get('date') == datetime.now().date().isoformat():
            self.load_result()
            return {'started': False, 'reason': 'repeat_requires_click'}
        if not resume and self.state.get('phase') in ('paused', 'error') and self.state.get('action') == 'open-app' and self.state.get('metrics'):
            return {'started': False, 'reason': 'resume_requires_click' if self.can_resume() else 'existing_record_needs_review'}
        if resume and not self.can_resume():
            return {'started': False, 'reason': 'no_paused_record'}
        saved = {**self.snapshot(), 'school': self.profile['school']} if resume else None
        if resume:
            context = self.record_data / 'active-run.json'
            if context.exists():
                record = json.loads(context.read_text(encoding='utf8'))
                if not matches_record(record, self.profile):
                    return {'started': False, 'reason': 'record_context_mismatch'}
                saved = {**saved, **record, 'metrics': saved.get('metrics') or record.get('metrics')}
        self.cancel.clear()

        def work():
            from runner_engine import Runner
            try:
                self.update(
                    phase='checking',
                    title='正在检查环境',
                    detail='准备恢复原记录。' if resume else '准备本次任务。',
                    progress=self.state.get('progress', 5) if resume else 5,
                    action='open-app' if resume else 'run',
                    metrics=self.state.get('metrics') if resume else None,
                    passed=self.state.get('passed', 0) if resume else 0,
                    resume_allowed=bool(resume),
                )
                env = self.environment()
                self.update(environment=env)
                try:
                    self.runner = Runner(self.app, self.record_data, self.update, self.cancel, self.campus_id, mumu=self.m, ocr=self._ocr)
                except TypeError:
                    self.runner = Runner(self.app, self.record_data, self.update, self.cancel, self.campus_id, mumu=self.m)
                self.runner.resume_state = saved
                self.runner.run()
            except InterruptedError:
                self.update(
                    phase='paused',
                    title='任务已暂停',
                    detail='已停止移动和计步，可点击继续当前记录。',
                    action='open-app',
                    resume_allowed=bool((self.runner and self.runner.start_requested) or (resume and saved)),
                )
            except BaseException as e:
                has_record = bool(self.runner and self.runner.start_requested)
                self.update(
                    phase='error',
                    title='已暂停并保留记录' if has_record else ('无法继续原记录' if resume else '暂时无法开始'),
                    detail=str(e),
                    action='open-app' if resume or has_record or '登录' in str(e) else 'run',
                    resume_allowed=has_record,
                )
                with (self.record_data / 'error.log').open('a', encoding='utf8') as f:
                    f.write(traceback.format_exc() + '\n')
            finally:
                self.runner = None

        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()
        return {'started': True}

    def archive_pending(self):
        folder = self.record_data / 'unverified-runs' / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        folder.mkdir(parents=True, exist_ok=False)
        for name in ('pending-result.json', 'active-run.json'):
            path = self.record_data / name
            if path.exists():
                (folder / name).write_bytes(path.read_bytes())
        (folder / 'review.json').write_text(
            json.dumps({'status': 'unverified', 'reason': 'user_requested_separate_new_attempt', 'not_marked_as_successful': True}, ensure_ascii=False, indent=2),
            encoding='utf8',
        )
        (self.record_data / 'pending-result.json').unlink()
        (self.record_data / 'active-run.json').unlink(missing_ok=True)
        self.previous_state = None
        self.update(phase='ready', title='准备另一次运行', detail='旧记录待核对信息已保留，开始单独的新记录。', metrics=None, passed=0, action='run', unverified_record_archive=str(folder))

    def select_instance(self, serial):
        from mumu_bridge import save_json
        with self.lock:
            if self.thread and self.thread.is_alive():
                raise ValueError('任务或检查正在进行，请暂停后切换小步点。')
            instance = self.m.resolve_instance(serial)
            if serial == self.instance_serial:
                self.m.android_user = instance['user_id']
                self.m.user_serial = serial
                return self.snapshot()
            target = self.data if serial == 0 else self.data / 'instances' / str(serial)
            target.mkdir(parents=True, exist_ok=True)
            campus_id = selected_campus(self.app, target) if (target / 'selected-campus.json').exists() else self.campus_id
            profile = load_profile(self.app, campus_id)
            profile['instance_serial'] = serial
            save_json(self.data / 'selected-instance.json', instance)
            self.instance_serial = serial
            self.instance_name = instance['name']
            self.m.android_user = instance['user_id']
            self.m.user_serial = serial
            self.instance_data = target
            self.campus_id, self.profile = campus_id, profile
            self.record_data = record_dir(target, campus_id)
            self.record_data.mkdir(parents=True, exist_ok=True)
            self.previous_state = self.read_previous_state(self.record_data)
            self.state = {'phase': 'ready', 'title': '已选择小步点', 'detail': self.instance_name,
                          'progress': 0, 'passed': 0, 'metrics': None, 'logs': [], 'action': 'run',
                          'school': profile['school'], 'campus_id': campus_id, 'background': '电脑后台已连接'}
            self.load_result()
            self.load_paused_state()
            self.update(detail=self.instance_name)
            return self.snapshot()

    def select_campus(self, campus_id):
        from mumu_bridge import save_json, has_running_record

        with self.lock:
            profile = load_profile(self.app, campus_id)
            if self.thread and self.thread.is_alive():
                raise ValueError('任务或环境检查正在进行，请暂停后切换校区。')
            if campus_id == self.campus_id:
                return self.snapshot()
            # Protect paused runs even when their school is not currently selected.
            records = [self.instance_data / 'active-run.json', *self.instance_data.glob('campuses/*/active-run.json')]
            try:
                running = has_running_record(self.m)
            except Exception:
                if any(p.exists() for p in records):
                    raise ValueError('无法核对原记录，请连接 MuMu 并处理原记录后切换校区。')
                running = False
            if running:
                raise ValueError('小步点仍有运动记录，请先处理原记录，再切换校区。')
            target = record_dir(self.instance_data, campus_id)
            target.mkdir(parents=True, exist_ok=True)
            save_json(self.instance_data / 'selected-campus.json', {'campus_id': campus_id})
            self.campus_id = campus_id
            self.profile = profile
            self.profile['instance_serial'] = self.instance_serial
            self.record_data = target
            self.previous_state = self.read_previous_state(target)
            self.state = {'phase': 'idle', 'title': '已切换校区', 'detail': profile['rules_summary'], 'progress': 0, 'passed': 0, 'metrics': None, 'logs': [], 'action': 'run', 'school': profile['school'], 'campus_id': campus_id, 'background': '电脑后台已连接'}
            self.load_result()
            self.load_paused_state()
            self.update(detail=profile.get('setup_message') or profile['rules_summary'])
            return self.snapshot()

    def stop(self):
        self.cancel.set()
        runner = self.runner
        motion = runner.motion if runner else None
        if motion:
            motion.stop.set()
        self.update(detail='正在停止移动并暂停原版运动。')

    def reverse(self, port):
        try:
            self.m.ensure_connected()
            self.m.adb('reverse', 'tcp:' + str(port), 'tcp:' + str(port), timeout=4)
        except Exception:
            pass


def make_handler(bridge):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, data):
            raw = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def authorized(self):
            ok = secrets.compare_digest(self.headers.get('X-Xbud-Token', ''), bridge.token)
            if ok:
                bridge.last_client = time.monotonic()
            return ok

        def do_GET(self):
            if self.path == '/health':
                self.send(200, {'app': 'xbud-local-bridge', 'version': APP_VERSION})
                return
            if not self.authorized():
                self.send(401, {'error': '连接凭据无效，请重新运行环境配置。'})
                return
            if self.path == '/instances':
                self.send(200, {'instances': bridge.m.app_instances(), 'selected_serial': bridge.instance_serial})
            elif self.path == '/state':
                self.send(200, bridge.snapshot())
            else:
                self.send(404, {'error': 'Not found'})

        def do_POST(self):
            if not self.authorized():
                self.send(401, {'error': 'Unauthorized'})
                return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 <= size <= 8192:
                    raise ValueError('Request too large')
                data = json.loads(self.rfile.read(size) or b'{}')
                selection = {'instance_serial': data['instance_serial']} if 'instance_serial' in data else {}
                if self.path == '/instance':
                    self.send(200, bridge.select_instance(data.get('instance_serial')))
                elif self.path == '/check':
                    self.send(200, {'checking': bridge.check()})
                elif self.path == '/start':
                    self.send(200, bridge.start(force=data.get('force') is True, automatic=data.get('automatic') is True, new_attempt=data.get('new_attempt') is True, **selection))
                elif self.path == '/resume':
                    self.send(200, bridge.start(resume=True, **selection))
                elif self.path == '/stop':
                    bridge.stop()
                    self.send(200, {'stopping': True})
                elif self.path == '/open-app':
                    bridge.m.adb('shell', 'am', 'start', '-n', 'run.xbud.android/run.xbud.android.mvp.ui.other.SplashActivity')
                    self.send(200, {'opened': True})
                elif self.path == '/campus':
                    self.send(200, bridge.select_campus(data.get('campus_id', '')))
                else:
                    self.send(404, {'error': 'Not found'})
            except Exception as e:
                self.send(400, {'error': str(e)})

    return Handler


def main():
    args = parser.parse_args()
    bridge = Bridge(args.root, args.data, mumu_root=args.mumu, port=args.port)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), make_handler(bridge))
    (Path(args.data) / 'bridge.pid').write_text(str(os.getpid()))

    def maintain():
        while True:
            bridge.reverse(args.port)
            time.sleep(10)

    threading.Thread(target=maintain, daemon=True).start()
    server.serve_forever()


if __name__ == '__main__':
    main()
