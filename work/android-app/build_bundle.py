"""Package plaintext .py source modules, portable Python runtime, APKs, and Setup.exe for v1.3.7."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import zipfile
from PIL import Image, ImageDraw, ImageFont

APP_VERSION = '1.3.7'
ROOT = Path(__file__).resolve().parents[2]
APP = Path(__file__).parent
REF_ROOT = Path(r'E:\AndroidLab\Xiaobudian')
RUNTIME_SRC = REF_ROOT / 'Runner/1.3.0/runtime'
CSC = Path(r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe')

STAGE = APP / 'bundle-stage'
RUNTIME = STAGE / 'runtime'
DEPLOY = STAGE / 'app'
ASSETS = DEPLOY / 'assets'


def stage_python_app(out_app_dir: Path) -> list[str]:
    modules = [
        ('bootstrap.py', APP / 'bootstrap.py'),
        ('bridge_server.py', APP / 'bridge_server.py'),
        ('runner_engine.py', APP / 'runner_engine.py'),
        ('vision_runner.py', APP / 'vision_runner.py'),
        ('checkpoint_calibration.py', APP / 'checkpoint_calibration.py'),
        ('campus_profiles.py', APP / 'campus_profiles.py'),
        ('mumu_bridge.py', ROOT / 'work/mumu/mumu_bridge.py'),
        ('campus_routes.py', ROOT / 'work/mumu/campus_routes.py'),
        ('campus_vision.py', ROOT / 'work/mumu/campus_vision.py'),
    ]
    names = []
    for rel_name, src_path in modules:
        if not src_path.is_file():
            raise RuntimeError(f'缺少源码模块：{src_path}')
        shutil.copy2(src_path, out_app_dir / rel_name)
        names.append(rel_name)
    return names


def build() -> None:
    if STAGE.exists():
        shutil.rmtree(STAGE)
    for p in (RUNTIME, DEPLOY, ASSETS):
        p.mkdir(parents=True, exist_ok=True)
    (ROOT / 'outputs').mkdir(parents=True, exist_ok=True)
    (ROOT / 'temp').mkdir(parents=True, exist_ok=True)
    (APP / 'build').mkdir(parents=True, exist_ok=True)

    if not RUNTIME_SRC.exists():
        raise RuntimeError(f'缺少便携 Python 运行时目录：{RUNTIME_SRC}')
    shutil.copytree(
        RUNTIME_SRC,
        RUNTIME,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '*.pyo', '*.pdb', 'test', 'tests'),
    )
    (RUNTIME / 'python312._pth').write_text(
        'python312.zip\n.\nDLLs\nLib/site-packages\n../app\nimport site\n',
        encoding='utf8',
    )

    py_entries = stage_python_app(DEPLOY)

    shutil.copy2(APP / 'ocr_worker.ps1', DEPLOY / 'ocr_worker.ps1')
    for source in (APP / 'assets').rglob('*.json'):
        rel_asset = source.relative_to(APP / 'assets')
        if 'evidence' in rel_asset.parts:
            continue
        dest_asset = ASSETS / rel_asset
        dest_asset.parent.mkdir(parents=True, exist_ok=True)
        if rel_asset.as_posix() == 'campus-catalog.json':
            catalog_data = json.loads(source.read_text(encoding='utf8'))
            catalog_data.pop('source_pdf', None)
            dest_asset.write_text(json.dumps(catalog_data, ensure_ascii=False, indent=2), encoding='utf8')
        else:
            shutil.copy2(source, dest_asset)

    runner_apk = ROOT / f'outputs/校园跑助手-v{APP_VERSION}-直装版.apk'
    reader_apk = REF_ROOT / 'outputs/MuMu-本地运动读数-v1.1.apk'
    orig_apk = REF_ROOT / 'work/awesome/input/xiaobudian-2.6.8-original.apk'
    for req in (runner_apk, reader_apk, orig_apk):
        if not req.exists():
            raise RuntimeError(f'缺少构建输入文件：{req}')

    shutil.copy2(runner_apk, ASSETS / 'runner.apk')
    shutil.copy2(reader_apk, ASSETS / 'ui-reader.apk')
    if (ASSETS / 'xiaobudian.apk').exists():
        (ASSETS / 'xiaobudian.apk').chmod(0o666)
    shutil.copyfile(orig_apk, ASSETS / 'xiaobudian.apk')

    im = Image.new('RGB', (720, 120), 'white')
    draw = ImageDraw.Draw(im)
    font = ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', 48)
    draw.text((24, 20), '中文识别环境正常', font=font, fill='black')
    im.save(ASSETS / 'ocr-check.png')

    (DEPLOY / 'uninstall.ps1').write_text(r'''param([string]$DataRoot = '')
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

    app_pyc_files = [str(p.relative_to(STAGE)) for p in DEPLOY.rglob('*.pyc')]
    if app_pyc_files:
        raise RuntimeError(f'app 目录存在多余 .pyc 文件：{app_pyc_files}')
    missing_py = [name for name in py_entries if not (DEPLOY / name).is_file()]
    if missing_py:
        raise RuntimeError(f'app 目录缺少 .py 源码：{missing_py}')
    app_exe_files = [str(p.relative_to(STAGE)) for p in DEPLOY.rglob('*.exe')]
    if app_exe_files:
        raise RuntimeError(f'app 目录存在多余 .exe 文件：{app_exe_files}')

    payload = APP / 'build/payload.zip'
    with zipfile.ZipFile(payload, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in STAGE.rglob('*'):
            if p.is_file():
                z.write(p, p.relative_to(STAGE).as_posix())

    dest = ROOT / f'outputs/校园跑助手-一键部署-v{APP_VERSION}-直装版.exe'
    os.environ['TEMP'] = os.environ['TMP'] = str(ROOT / 'temp')
    cmd = [
        str(CSC),
        '/nologo',
        '/codepage:65001',
        '/target:winexe',
        '/platform:x64',
        '/optimize+',
        f'/out:{dest}',
        f'/resource:{payload},payload.zip',
        '/reference:System.Windows.Forms.dll',
        '/reference:System.Drawing.dll',
        '/reference:System.IO.Compression.dll',
        '/reference:System.IO.Compression.FileSystem.dll',
        '/reference:System.Web.Extensions.dll',
        str(APP / 'Setup.cs'),
        str(APP / 'SetupEnv.cs'),
    ]
    p = subprocess.run(cmd, capture_output=True)
    (APP / 'build/setup-compile.log').write_bytes(p.stdout + p.stderr)
    if p.returncode:
        raise RuntimeError(p.stdout.decode('utf8', 'replace') + p.stderr.decode('utf8', 'replace'))

    manifest = {
        'version': APP_VERSION,
        'apk': {'path': str(runner_apk), 'sha256': hashlib.sha256(runner_apk.read_bytes()).hexdigest()},
        'installer': {
            'path': str(dest),
            'sha256': hashlib.sha256(dest.read_bytes()).hexdigest(),
            'bytes': dest.stat().st_size,
        },
        'python_source_files': py_entries,
        'includes_python_numpy_pillow': True,
        'mumu_auto_detect': True,
        'windows_chinese_ocr_required': True,
    }
    (ROOT / f'outputs/校园跑助手-v{APP_VERSION}-直装版-manifest.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf8'
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    build()
