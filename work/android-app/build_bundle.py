"""Package plaintext .py source modules, lightweight portable Python runtime, APKs, and Setup.exe for v1.3.17."""
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from tempfile import TemporaryDirectory
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from apk_build import APP, APP_VERSION, OUTPUTS, READER, RUNNER_APK, TEMP, WORK, build_apk, build_root, publish_file


def stage_python_app(out_app_dir: Path) -> list[str]:
    modules = [
        APP / 'bootstrap.py',
        APP / 'bridge_server.py',
        APP / 'runner_engine.py',
        APP / 'vision_runner.py',
        APP / 'checkpoint_calibration.py',
        APP / 'campus_profiles.py',
        WORK / 'mumu/mumu_bridge.py',
        WORK / 'mumu/campus_routes.py',
        WORK / 'mumu/campus_vision.py',
    ]
    for source in modules:
        shutil.copy2(source, out_app_dir / source.name)
    return [source.name for source in modules]


PRUNE_DLLS = (
    'tcl86t.dll',
    'tk86t.dll',
    '_tkinter.pyd',
    'sqlite3.dll',
    '_sqlite3.pyd',
    '_msi.pyd',
    '_ctypes_test.pyd',
    '_testcapi.pyd',
    '_testclinic.pyd',
    '_testbuffer.pyd',
    '_testinternalcapi.pyd',
    '_testmultiphase.pyd',
    '_testsinglephase.pyd',
    '_testconsole.pyd',
    '_testimportmultiple.pyd',
)


def prune_runtime(runtime_dir: Path) -> None:
    dll_dir = runtime_dir / 'DLLs'
    if dll_dir.is_dir():
        for name in PRUNE_DLLS:
            (dll_dir / name).unlink(missing_ok=True)
    tcl_dir = runtime_dir / 'tcl'
    if tcl_dir.is_dir():
        shutil.rmtree(tcl_dir, ignore_errors=True)


_OUTPUT_VERSION_RE = re.compile(
    r'^校园跑助手-(?:一键部署-)?v(?P<ver>\d+\.\d+(?:\.\d+)*)(?:-直装版)?(?:-manifest\.json|\.apk|\.exe)$',
    re.IGNORECASE,
)


def resolve_python_runtime(reference: Path) -> Path:
    env_rt = os.environ.get('XBUD_PYTHON_RUNTIME', '').strip()
    if env_rt:
        return Path(env_rt)
    candidates = [reference / 'dev/campus-runner-open/runtime']
    runner_dir = reference / 'Runner'
    if runner_dir.is_dir():
        runner_rts = sorted(
            (p / 'runtime' for p in runner_dir.iterdir() if p.is_dir() and (p / 'runtime').is_dir()),
            key=lambda p: p.parent.name,
            reverse=True,
        )
        candidates.extend(runner_rts)
    candidates.append(Path(sys.executable).resolve().parent)
    for cand in candidates:
        if (cand / 'pythonw.exe').is_file() and (cand / 'python312.zip').is_file():
            return cand
    return candidates[0]


def cleanup_old_outputs(outputs_dir: Path, current_version: str) -> list[str]:
    removed = []
    if not outputs_dir.is_dir():
        return removed
    for entry in sorted(outputs_dir.iterdir(), key=lambda p: p.name):
        if not entry.is_file():
            continue
        match = _OUTPUT_VERSION_RE.match(entry.name)
        if not match or match.group('ver').lower() == current_version.lower():
            continue
        try:
            entry.unlink()
            removed.append(entry.name)
        except OSError:
            pass
    return removed


def build() -> None:
    reference = build_root()
    runtime_src = resolve_python_runtime(reference)
    bundle_original = os.environ.get('XBUD_BUNDLE_ORIGINAL_APK') == '1'
    original_apk = Path(os.environ.get('XBUD_ORIGINAL_APK') or reference / 'work/awesome/input/xiaobudian-2.6.8-original.apk')
    csc = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    required = [runtime_src / 'pythonw.exe', runtime_src / 'python312.zip', csc]
    if bundle_original:
        required.append(original_apk)
    for item in required:
        if not item.is_file():
            raise FileNotFoundError(f'缺少安装包构建依赖：{item}')

    OUTPUTS.mkdir(exist_ok=True)
    TEMP.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='installer-', dir=TEMP) as directory:
        build_installer(Path(directory), runtime_src, original_apk if bundle_original else None, csc)


def build_installer(stage, runtime_src, original_apk, csc):
    contents = stage / 'contents'
    runtime = contents / 'runtime'
    deploy = contents / 'app'
    assets = deploy / 'assets'
    assets.mkdir(parents=True)
    build_apk(APP, assets / 'runner.apk')
    build_apk(READER, assets / 'ui-reader.apk')
    if original_apk is not None:
        shutil.copyfile(original_apk, assets / 'xiaobudian.apk')
    shutil.copytree(
        runtime_src,
        runtime,
        ignore=shutil.ignore_patterns(
            '__pycache__', '*.pyc', '*.pyo', '*.pdb', 'test', 'tests',
            'debugpy*', 'pip*', 'setuptools*', 'wheel*', 'pkg_resources*',
        ),
    )
    prune_runtime(runtime)
    (runtime / 'python312._pth').write_text(
        'python312.zip\n.\nDLLs\nLib/site-packages\n../app\nimport site\n',
        encoding='utf8',
    )

    py_entries = stage_python_app(deploy)

    shutil.copy2(APP / 'ocr_worker.ps1', deploy / 'ocr_worker.ps1')
    for source in (APP / 'assets').rglob('*.json'):
        rel_asset = source.relative_to(APP / 'assets')
        if 'evidence' in rel_asset.parts:
            continue
        dest_asset = assets / rel_asset
        dest_asset.parent.mkdir(parents=True, exist_ok=True)
        if rel_asset.as_posix() == 'campus-catalog.json':
            catalog_data = json.loads(source.read_text(encoding='utf8'))
            catalog_data.pop('source_pdf', None)
            dest_asset.write_text(json.dumps(catalog_data, ensure_ascii=False, indent=2), encoding='utf8')
        else:
            shutil.copy2(source, dest_asset)

    im = Image.new('RGB', (720, 120), 'white')
    draw = ImageDraw.Draw(im)
    font = ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', 48)
    draw.text((24, 20), '中文识别环境正常', font=font, fill='black')
    im.save(assets / 'ocr-check.png')

    (deploy / 'uninstall.ps1').write_text(r'''param([string]$DataRoot = '')
$ErrorActionPreference='Stop'
if (-not $DataRoot) {
    $DataRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\data'))
}
$configPath = Join-Path $DataRoot 'connection.json'
if (Test-Path -LiteralPath $configPath) {
    $config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
    $headers = @{'X-Xbud-Token'=$config.token}
    try {
        $null = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:38261/stop' -Headers $headers -Body '{}' -ContentType 'application/json' -TimeoutSec 5
        for($i=0; $i -lt 30; $i++) {
            $state = Invoke-RestMethod -Uri 'http://127.0.0.1:38261/state' -Headers $headers -TimeoutSec 5
            if($state.phase -notin @('checking','preparing','running','finishing')){break}
            Start-Sleep -Seconds 1
        }
        if($state.phase -in @('preparing','running','finishing')){throw '请先在 MuMu 中暂停任务，再移除后台。'}
    } catch [System.Net.WebException] {}
}
Unregister-ScheduledTask -TaskName 'XbudRunnerBridge' -Confirm:$false -ErrorAction SilentlyContinue
$pidFile = Join-Path $DataRoot 'bridge.pid'
if(Test-Path -LiteralPath $pidFile){
    $bridgePid = [int](Get-Content -LiteralPath $pidFile -Raw)
    $process = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $bridgePid) -ErrorAction SilentlyContinue
    if($process -and $process.CommandLine -like '*bridge_server*'){Stop-Process -Id $bridgePid}
}
Write-Output '后台已停止，登录启动已取消。可自行删除 Runner 目录；MuMu 和小步点数据会保留。'
''', encoding='utf-8-sig')

    payload = stage / 'payload.zip'
    with zipfile.ZipFile(payload, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(contents.rglob('*')):
            if p.is_file():
                z.write(p, p.relative_to(contents).as_posix())

    staged_installer = stage / 'Setup.exe'
    cmd = [
        str(csc),
        '/nologo',
        '/codepage:65001',
        '/target:winexe',
        '/platform:x64',
        '/optimize+',
        f'/out:{staged_installer}',
        f'/resource:{payload},payload.zip',
        '/reference:System.Windows.Forms.dll',
        '/reference:System.Drawing.dll',
        '/reference:System.IO.Compression.dll',
        '/reference:System.IO.Compression.FileSystem.dll',
        '/reference:System.Web.Extensions.dll',
        str(APP / 'Setup.cs'),
        str(APP / 'SetupEnv.cs'),
    ]
    env = {**os.environ, 'TEMP': str(stage), 'TMP': str(stage)}
    p = subprocess.run(cmd, capture_output=True, env=env)
    if p.returncode:
        raise RuntimeError(p.stdout.decode('utf8', 'replace') + p.stderr.decode('utf8', 'replace'))

    if original_apk is None and staged_installer.stat().st_size >= 60 * 1024 * 1024:
        raise RuntimeError(f'安装器体积超过 60 MB 限制：{staged_installer.stat().st_size} 字节')
    runner_apk = OUTPUTS / RUNNER_APK
    dest = OUTPUTS / f'校园跑助手-一键部署-v{APP_VERSION}-直装版.exe'
    manifest = {
        'version': APP_VERSION,
        'apk': {'path': str(runner_apk), 'sha256': sha256(assets / 'runner.apk')},
        'installer': {
            'path': str(dest),
            'sha256': sha256(staged_installer),
            'bytes': staged_installer.stat().st_size,
        },
        'python_source_files': py_entries,
        'includes_python_numpy_pillow': True,
        'includes_original_apk': original_apk is not None,
        'mumu_auto_detect': True,
        'windows_chinese_ocr_required': True,
    }
    report = stage / 'manifest.json'
    details = json.dumps(manifest, ensure_ascii=False, indent=2)
    report.write_text(details, encoding='utf8')
    (APP / 'build').mkdir(exist_ok=True)
    publish_file(payload, APP / 'build/payload.zip')
    publish_file(assets / 'runner.apk', runner_apk)
    publish_file(staged_installer, dest)
    publish_file(report, OUTPUTS / f'校园跑助手-v{APP_VERSION}-直装版-manifest.json')
    removed_outputs = cleanup_old_outputs(OUTPUTS, APP_VERSION)
    if removed_outputs:
        print('已清理旧版输出文件：' + ', '.join(removed_outputs), flush=True)
    print(details)


def sha256(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


if __name__ == '__main__':
    build()
