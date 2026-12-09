"""Build and verify the Android APKs from the checked-in sources."""
import os
import shutil
import subprocess
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory, mkstemp
from xml.etree import ElementTree

WORK = Path(__file__).resolve().parent
ROOT = WORK.parent
APP = WORK / 'android-app'
READER = WORK / 'mumu/ui-reader'
OUTPUTS = ROOT / 'outputs'
APP_VERSION = '1.3.13'
RUNNER_APK = f'校园跑助手-v{APP_VERSION}-直装版.apk'
READER_APK = 'MuMu-本地运动读数-v1.1.apk'


def build_root():
    return Path(os.environ.get('XBUD_BUILD_ROOT') or r'E:\AndroidLab\Xiaobudian')


TEMP = Path(os.environ.get('XBUD_BUILD_TEMP') or build_root() / 'temp/campus-runner-open')


def publish_file(source, destination):
    """Publish a completed artifact atomically on its destination volume."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = mkstemp(prefix=destination.name + '.', suffix='.tmp', dir=destination.parent)
    os.close(descriptor)
    try:
        shutil.copy2(source, temporary)
        os.replace(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)


def build_apk(source, output):
    reference = build_root()
    sdk = Path(os.environ.get('ANDROID_SDK_ROOT') or os.environ.get('ANDROID_HOME')
               or reference / 'toolchain/android-sdk')
    tools = sdk / 'build-tools/36.0.0'
    android = sdk / 'platforms/android-37.0/android.jar'
    ecj = Path(os.environ.get('XBUD_ECJ_JAR') or reference / 'work/tools/ecj-3.26.0.jar')
    sign_key = Path(os.environ.get('XBUD_APK_KEY') or reference / 'work/diagnostic/build/diagnostic.pk8')
    sign_cert = Path(os.environ.get('XBUD_APK_CERT') or reference / 'work/diagnostic/build/diagnostic.der')
    java_home = os.environ.get('JAVA_HOME')
    java = Path(java_home) / 'bin/java.exe' if java_home else shutil.which('java')

    required = (
        java, android, ecj, sign_key, sign_cert, tools / 'aapt2.exe',
        tools / 'zipalign.exe', tools / 'core-lambda-stubs.jar',
        tools / 'lib/d8.jar', tools / 'lib/apksigner.jar',
    )
    missing = [str(path or 'java.exe (JAVA_HOME/PATH)') for path in required
               if path is None or not Path(path).is_file()]
    if missing:
        raise FileNotFoundError('缺少 Android 构建依赖：\n' + '\n'.join(missing))

    manifest = source / 'AndroidManifest.xml'
    min_sdk = ElementTree.parse(manifest).find('uses-sdk').attrib[
        '{http://schemas.android.com/apk/res/android}minSdkVersion'
    ]
    TEMP.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='apk-', dir=TEMP) as temp:
        stage = Path(temp)
        staged_source = stage / 'source'
        staged_source.mkdir()
        shutil.copy2(manifest, staged_source / 'AndroidManifest.xml')
        for directory in ('src', 'res'):
            if (source / directory).is_dir():
                shutil.copytree(source / directory, staged_source / directory)
        manifest = staged_source / 'AndroidManifest.xml'
        jvm = [java, '-Xmx384m', f'-Djava.io.tmpdir={stage}']
        env = {**os.environ, 'TEMP': temp, 'TMP': temp}

        def run(label, *args):
            result = subprocess.run([str(arg) for arg in args], capture_output=True, cwd=staged_source, env=env)
            if result.returncode:
                detail = (result.stdout + result.stderr).decode('utf8', 'replace')
                raise RuntimeError(f'{label} 失败 (退出码 {result.returncode})\n{detail}')
            print(f'{source.name}: {label} OK', flush=True)

        link = [tools / 'aapt2.exe', 'link', '-o', stage / 'base.apk', '-I', android,
                '--manifest', manifest]
        sources = sorted((staged_source / 'src').rglob('*.java'))
        if (staged_source / 'res').is_dir():
            resources = stage / 'resources.zip'
            generated = stage / 'generated'
            run('resources', tools / 'aapt2.exe', 'compile', '--dir', 'res', '-o', resources)
            run('manifest', *link, '--java', generated, resources)
            sources.extend(sorted(generated.rglob('*.java')))
        else:
            run('manifest', *link)

        classes = stage / 'classes'
        dex = stage / 'dex'
        classes.mkdir()
        dex.mkdir()
        bootclasspath = os.pathsep.join(map(str, (android, tools / 'core-lambda-stubs.jar')))
        run('compile', *jvm, '-cp', ecj, 'org.eclipse.jdt.internal.compiler.batch.Main',
            '-source', '1.8', '-target', '1.8', '-encoding', 'UTF-8',
            '-bootclasspath', bootclasspath, '-d', classes, *sources)
        run('dex', *jvm, '-cp', tools / 'lib/d8.jar', 'com.android.tools.r8.D8',
            '--lib', android, '--min-api', min_sdk, '--output', dex, *sorted(classes.rglob('*.class')))

        unsigned = stage / 'unsigned.apk'
        with zipfile.ZipFile(stage / 'base.apk') as base, zipfile.ZipFile(unsigned, 'w') as apk:
            for name in base.namelist():
                compression = zipfile.ZIP_STORED if name == 'resources.arsc' else zipfile.ZIP_DEFLATED
                apk.writestr(name, base.read(name), compress_type=compression)
            for dex_file in sorted(dex.glob('classes*.dex')):
                apk.write(dex_file, dex_file.name, compress_type=zipfile.ZIP_DEFLATED)
        aligned = stage / 'aligned.apk'
        signed = stage / 'signed.apk'
        signer = [*jvm, '-cp', tools / 'lib/apksigner.jar', 'com.android.apksigner.ApkSignerTool']
        run('align', tools / 'zipalign.exe', '-f', '4', unsigned, aligned)
        run('sign', *signer, 'sign', '--key', sign_key, '--cert', sign_cert,
            '--v4-signing-enabled', 'false', '--out', signed, aligned)
        run('verify', *signer, 'verify', signed)
        publish_file(signed, output)
    print(output)
