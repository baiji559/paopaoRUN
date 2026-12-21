"""Install local prerequisites and connect the MuMu APK without a Python setup."""
import argparse, json, os, re, shutil, stat, subprocess, sys, time, http.client, signal, winreg
from pathlib import Path

APP_VERSION = '1.3.15'
PORT = 38261
_VERSION_DIR_RE = re.compile(r'^\d+\.\d+(?:\.\d+)*(?:-[A-Za-z0-9._-]+)?$')


APP = Path(__file__).resolve().parent
INSTALL = APP.parent
RUNTIME = INSTALL / 'runtime'


def default_base_root():
    if INSTALL.parent.name.lower() == 'runner':
        return INSTALL.parents[1]
    return Path(r'E:\AndroidLab\Xiaobudian')


def is_valid_mumu(path):
    if not path:
        return False
    try:
        return (Path(path) / 'nx_main' / 'mumu-cli.exe').exists()
    except OSError:
        return False


def detect_mumu_root(base_root, data_dir):
    cfg = data_dir / 'config.json'
    candidates = []
    if cfg.exists():
        try:
            saved = json.loads(cfg.read_text(encoding='utf8')).get('mumu_root', '')
            if saved:
                candidates.append(saved)
        except Exception:
            pass
    candidates.append(str(Path(base_root) / 'MuMu'))
    candidates.append(r'E:\AndroidLab\Xiaobudian\MuMu')

    sub_keys = [
        r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',
        r'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall',
    ]
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for sub in sub_keys:
            try:
                with winreg.OpenKey(hive, sub) as rk:
                    count = winreg.QueryInfoKey(rk)[0]
                    for i in range(count):
                        try:
                            name = winreg.EnumKey(rk, i)
                            with winreg.OpenKey(rk, name) as ak:
                                try:
                                    disp = str(winreg.QueryValueEx(ak, 'DisplayName')[0])
                                except OSError:
                                    disp = ''
                                if 'mumu' in disp.lower() or 'mumu' in name.lower():
                                    for val_name in ('InstallLocation', 'DisplayIcon', 'UninstallString'):
                                        try:
                                            raw = str(winreg.QueryValueEx(ak, val_name)[0]).strip().strip('"')
                                            if ',' in raw and '.exe' in raw.lower():
                                                raw = raw.rsplit(',', 1)[0].strip()
                                            p = Path(raw)
                                            if p.is_file():
                                                p = p.parent
                                            candidates.extend([str(p), str(p.parent), str(p.parent.parent)])
                                        except OSError:
                                            pass
                        except OSError:
                            pass
            except OSError:
                pass

    rel_dirs = [
        r'Program Files\Netease\MuMuPlayer-12.0',
        r'Program Files\Netease\MuMu Player 12',
        r'Program Files\Netease\MuMuPlayerGlobal-12.0',
        r'Program Files (x86)\Netease\MuMuPlayer-12.0',
        r'Program Files (x86)\Netease\MuMu Player 12',
        r'Netease\MuMuPlayer-12.0',
        r'Netease\MuMu Player 12',
        r'MuMuPlayer-12.0',
        r'MuMu Player 12',
        r'MuMu',
        r'AndroidLab\Xiaobudian\MuMu',
    ]
    for letter in 'DEFGHIJKLMNOPQRSTUVWXYZC':
        drive = Path(f'{letter}:\\')
        try:
            if drive.exists():
                for rel in rel_dirs:
                    candidates.append(str(drive / rel))
        except OSError:
            pass

    for cand in candidates:
        if is_valid_mumu(cand):
            return Path(cand)
    return Path(base_root) / 'MuMu'


def command(args, timeout=60):
    p = subprocess.run(
        [str(a) for a in args],
        capture_output=True,
        timeout=timeout,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    if p.returncode:
        raise RuntimeError((p.stdout + p.stderr).decode('utf8', 'replace')[-800:])
    return p.stdout.decode('utf8', 'replace')


def bridge_request(path, token=None, port=PORT):
    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
    try:
        headers = {'X-Xbud-Token': token} if token else {}
        connection.request('GET', path, headers=headers)
        response = connection.getresponse()
        result = json.loads(response.read())
        if response.status != 200:
            raise RuntimeError('无法核验本机后台状态。')
        return result
    finally:
        connection.close()


def health(expected_version=None, port=PORT):
    try:
        result = bridge_request('/health', port=port)
        return result.get('app') == 'xbud-local-bridge' and (
            expected_version is None or result.get('version') == expected_version
        )
    except Exception:
        return False


def windows_argv(line):
    import ctypes
    from ctypes import wintypes
    parse = ctypes.windll.shell32.CommandLineToArgvW
    parse.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    parse.restype = ctypes.POINTER(wintypes.LPWSTR)
    count = ctypes.c_int()
    argv = parse(line, ctypes.byref(count))
    if not argv:
        return []
    try:
        return [argv[i] for i in range(count.value)]
    finally:
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = [ctypes.c_void_p]
        free.restype = ctypes.c_void_p
        free(argv)


def bridge_process(root, data, port=PORT):
    # PID files can be stale. Identify only this installation's exact service.
    query = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
        "@(Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' OR Name='python.exe'\" | "
        "Select-Object ProcessId,ExecutablePath,CommandLine) | ConvertTo-Json -Compress"
    )
    rows = json.loads(command(['powershell.exe', '-NoProfile', '-Command', query]) or '[]')
    if isinstance(rows, dict):
        rows = [rows]
    matches = []
    for row in rows:
        executable = Path(row.get('ExecutablePath') or '')
        try:
            relative = executable.resolve().relative_to((Path(root) / 'Runner').resolve())
            if len(relative.parts) != 3 or relative.parts[1].lower() != 'runtime':
                continue
            args = windows_argv(row.get('CommandLine') or '')
            def option(name):
                return args[args.index(name) + 1]
            if option('-m') != 'bridge_server' or option('--port') != str(port):
                continue
            if Path(option('--root')).resolve() != Path(root).resolve():
                continue
            if Path(option('--data')).resolve() != Path(data).resolve():
                continue
            if Path(args[0]).resolve() != executable.resolve():
                continue
            matches.append(int(row['ProcessId']))
        except (ValueError, IndexError, OSError):
            continue
    if len(matches) != 1:
        raise RuntimeError('旧后台进程身份无法唯一确认，请先退出旧后台后重试。')
    return matches[0]


def assert_bridge_idle(data, port=PORT):
    config = json.loads((data / 'connection.json').read_text(encoding='utf8'))
    state = bridge_request('/state', config['token'], port=port)
    if state.get('phase') in ('checking', 'preparing', 'running', 'finishing') or state.get('can_select_campus') is not True:
        raise RuntimeError('后台任务尚未空闲，请在任务结束后再升级。')


def start_bridge(root, data, mumu_root, port=PORT):
    hp = (lambda expected=None: health(expected)) if port == PORT else (lambda expected=None: health(expected, port=port))
    abi = (lambda: assert_bridge_idle(data)) if port == PORT else (lambda: assert_bridge_idle(data, port=port))
    bp = (lambda: bridge_process(root, data)) if port == PORT else (lambda: bridge_process(root, data, port=port))
    if hp(APP_VERSION):
        return
    if hp():
        abi()
        pid = bp()
        # Recheck immediately before replacing an inactive process; never stop a run.
        abi()
        os.kill(pid, signal.SIGTERM)
        for _ in range(20):
            if not hp():
                break
            time.sleep(0.2)
        if hp():
            raise RuntimeError('旧后台仍在运行，更新未完成。请退出旧后台后重试。')
    with (data / 'bridge-start.log').open('ab') as log:
        child = subprocess.Popen(
            [
                str(RUNTIME / 'pythonw.exe'), '-B', '-m', 'bridge_server',
                '--root', str(root), '--data', str(data),
                '--mumu', str(mumu_root), '--port', str(port),
            ],
            cwd=APP,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            close_fds=True,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
    for _ in range(30):
        if hp(APP_VERSION):
            return
        if child.poll() is not None:
            break
        time.sleep(0.5)
    raise RuntimeError(f'电脑后台未能启动到 {APP_VERSION}，请检查 {data / "bridge-start.log"}。')


def ensure_ocr(root):
    query = "[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]::AvailableRecognizerLanguages | ForEach-Object {$_.LanguageTag}"
    languages = command(['powershell.exe', '-NoProfile', '-Command', query], timeout=30)
    if 'zh-Hans-CN' in languages or 'zh-CN' in languages:
        return
    print('正在请求 Windows 安装简体中文文字识别组件；如出现系统确认，请允许安装。', flush=True)
    scratch_dir = root / 'temp'
    scratch_dir.mkdir(parents=True, exist_ok=True)
    script = APP / 'install-ocr.ps1'
    script.write_text(
        "$ErrorActionPreference='Stop'\n"
        f"Add-WindowsCapability -Online -Name 'Language.OCR~~~zh-CN~0.0.1.0' -ScratchDirectory '{scratch_dir}' | Out-Null\n",
        encoding='utf-8-sig',
    )
    launch = (
        "$p=Start-Process -FilePath powershell.exe -Verb RunAs -WindowStyle Hidden -Wait -PassThru "
        f"-ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File','{script}');exit $p.ExitCode"
    )
    command(['powershell.exe', '-NoProfile', '-Command', launch], timeout=1200)
    languages = command(['powershell.exe', '-NoProfile', '-Command', query], timeout=30)
    if not ('zh-Hans-CN' in languages or 'zh-CN' in languages):
        raise RuntimeError('Windows 中文文字识别尚未就绪，请稍后重新运行配置。')


def install_task(root, data, mumu_root):
    # Only the bridge starts at logon; it never starts an exercise by itself.
    script = APP / 'install-task.ps1'
    arg_str = f'-B -m bridge_server --root "{root}" --data "{data}" --mumu "{mumu_root}" --port {PORT}'
    script.write_text(
        "$ErrorActionPreference='Stop'\n"
        "$who=[Security.Principal.WindowsIdentity]::GetCurrent().Name\n"
        f"$action=New-ScheduledTaskAction -Execute '{RUNTIME / 'pythonw.exe'}' -Argument '{arg_str}' -WorkingDirectory '{APP}'\n"
        "$trigger=New-ScheduledTaskTrigger -AtLogOn -User $who\n"
        "$principal=New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited\n"
        "$settings=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew\n"
        "Register-ScheduledTask -TaskName 'XbudRunnerBridge' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description '校园跑助手本机后台；不自动创建运动记录。' -Force | Out-Null\n",
        encoding='utf-8-sig',
    )
    try:
        command(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', script])
        return True
    except Exception as e:
        (data / 'startup-install-error.txt').write_text(str(e), encoding='utf8')
        return False


def save_runtime_config(root, data, mumu_root):
    cfg_path = data / 'config.json'
    cfg = {}
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding='utf8'))
        except Exception:
            cfg = {}
    cfg.update({'root': str(root), 'mumu_root': str(mumu_root), 'version': APP_VERSION})
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf8')


def _make_writable_and_retry(func, path, exc):
    try:
        os.chmod(path, stat.S_IWRITE)
    except OSError:
        pass
    func(path)


def cleanup_old_versions(root, current_version=APP_VERSION):
    runner_dir = Path(root) / 'Runner'
    current_dir = runner_dir / current_version
    if not ((current_dir / 'runtime' / 'pythonw.exe').is_file() and (current_dir / 'app' / 'bridge_server.py').is_file()):
        return {'removed': [], 'retained': []}
    is_junction = getattr(os.path, 'isjunction', lambda p: False)
    removed = []
    retained = []
    for entry in sorted(runner_dir.iterdir(), key=lambda p: p.name):
        name = entry.name
        if name.lower() in ('data', 'temp', current_version.lower()):
            continue
        if not _VERSION_DIR_RE.fullmatch(name):
            continue
        if not entry.is_dir() or entry.is_symlink() or is_junction(entry):
            continue
        deleted = False
        for attempt in range(5):
            try:
                shutil.rmtree(entry, onexc=_make_writable_and_retry)
                deleted = True
                break
            except OSError:
                if attempt < 4:
                    time.sleep(0.25)
        if deleted:
            removed.append(name)
        else:
            retained.append(name)
    return {'removed': removed, 'retained': retained}


def emit_stage(stage, status, detail, progress):
    clean = str(detail).replace('|', '｜').replace('\r', ' ').replace('\n', ' ')
    print(f'@@STAGE|{stage}|{status}|{clean}|{progress}', flush=True)


def install(root, data, mumu_root, verify=True):
    emit_stage(3, 'running', '正在检查运行库并连接 MuMu 模拟器…', 50)
    import numpy, PIL
    print('运行环境正常：Python ' + sys.version.split()[0] + ' / NumPy ' + numpy.__version__, flush=True)
    save_runtime_config(root, data, mumu_root)
    try:
        from mumu_bridge import MuMu, RUN_PERMISSIONS
    except ImportError:
        sys.path.insert(0, str(APP.parent / 'mumu'))
        from mumu_bridge import MuMu, RUN_PERMISSIONS
    m = MuMu(mumu_root=mumu_root)
    if not m.cli_exe.exists():
        raise RuntimeError(f'未找到 MuMu 模拟器（检测路径：{mumu_root}）。请在安装界面手动选择 MuMu 安装目录后重试。')
    try:
        m.ensure_connected(auto_launch=False)
        ready = True
    except Exception:
        ready = False
    if not ready:
        emit_stage(3, 'running', '正在启动 MuMu 模拟器，等待安卓系统就绪…', 56)
        m.ensure_connected(auto_launch=True, timeout=120)
    base = [m.adb_exe, '-s', m.serial]
    emit_stage(3, 'running', '正在检查 Windows 简体中文识别组件…', 66)
    ensure_ocr(root)
    emit_stage(3, 'done', 'MuMu 已连接 · 中文识别环境正常', 72)

    emit_stage(4, 'running', '正在启动本机后台桥接服务…', 76)
    start_bridge(root, data, mumu_root)
    config = json.loads((data / 'connection.json').read_text(encoding='utf8'))
    emit_stage(4, 'running', '正在建立模拟器端口映射与登录自启任务…', 84)
    command([*base, 'reverse', f'tcp:{PORT}', f'tcp:{PORT}'])
    automatic = install_task(root, data, mumu_root)
    emit_stage(4, 'done', '本机后台服务与端口映射已就绪', 88)

    emit_stage(5, 'running', '正在安装本地运动读数组件…', 91)
    result = command([*base, 'install', '-r', APP / 'assets' / 'ui-reader.apk'], timeout=120)
    if 'Success' not in result:
        raise RuntimeError('安卓组件安装失败：ui-reader.apk')
    emit_stage(5, 'running', '正在安装校园跑助手 v1.3.15 应用…', 95)
    result = command([*base, 'install', '-r', APP / 'assets' / 'runner.apk'], timeout=120)
    if 'Success' not in result:
        raise RuntimeError('安卓组件安装失败：runner.apk')
    command([*base, 'shell', 'pm', 'grant', 'local.xbud.runner', 'android.permission.POST_NOTIFICATIONS'])
    m.grant_permissions('run.xbud.android', RUN_PERMISSIONS)
    command([
        *base,
        'shell',
        'am',
        'start',
        '-n',
        'local.xbud.runner/.MainActivity',
        '--es',
        'connection_token',
        config['token'],
        '--ez',
        'verify_only',
        'true' if verify else 'false',
    ])
    cleanup = cleanup_old_versions(root, APP_VERSION)
    report = {
        'installed': True,
        'version': APP_VERSION,
        'apk': 'local.xbud.runner',
        'root': str(root),
        'mumu_root': str(mumu_root),
        'portable_python': str(RUNTIME / 'python.exe'),
        'startup_task': automatic,
        'verify_only': verify,
        'no_new_run_started_by_installer': verify,
        'removed_old_versions': cleanup['removed'],
    }
    (data / 'installation-result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    done_msg = '安卓组件已就绪，已在模拟器内打开校园跑助手'
    if cleanup['removed']:
        done_msg += f'（已清理旧版 {len(cleanup["removed"])} 个）'
    emit_stage(5, 'done', done_msg, 100)
    print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--install', action='store_true')
    p.add_argument('--start', action='store_true')
    p.add_argument('--runtime-check', action='store_true')
    p.add_argument('--root', default='')
    p.add_argument('--data', default='')
    p.add_argument('--mumu', default='')
    p.add_argument('--port', type=int, default=PORT)
    args = p.parse_args()

    try:
        if args.runtime_check:
            import numpy, PIL
            print(json.dumps({
                'python': sys.version.split()[0],
                'numpy': numpy.__version__,
                'pillow': PIL.__version__,
                'prefix': sys.prefix,
                'path': sys.path,
                'app': str(APP),
            }, ensure_ascii=False))
        else:
            base_root = Path(args.root) if args.root else default_base_root()
            data_dir = Path(args.data) if args.data else (base_root / 'Runner/data')
            data_dir.mkdir(parents=True, exist_ok=True)
            temp_dir = base_root / 'temp'
            temp_dir.mkdir(parents=True, exist_ok=True)
            os.environ.update(TEMP=str(temp_dir), TMP=str(temp_dir), PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1')
            mumu_dir = Path(args.mumu) if args.mumu else detect_mumu_root(base_root, data_dir)
            if args.install:
                install(base_root, data_dir, mumu_dir, verify=True)
            else:
                start_bridge(base_root, data_dir, mumu_dir, port=args.port)
                print('后台已启动。')
    except Exception as e:
        print('配置失败：' + str(e), file=sys.stderr)
        sys.exit(1)
