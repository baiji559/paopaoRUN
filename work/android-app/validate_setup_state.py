"""Compile and exercise the installer state classifier on isolated fake files."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
import sys

APP = Path(__file__).resolve().parent
sys.path.insert(0,str(APP.parent))
from apk_build import TEMP, APP_VERSION

class SetupStateTests(unittest.TestCase):
    def test_fresh_partial_copied_and_complete_installations(self):
        compiler=Path(os.environ.get('WINDIR',r'C:\Windows'))/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
        TEMP.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='setup-state-',dir=TEMP) as folder:
            stage=Path(folder).resolve()
            self.assertTrue(stage.is_relative_to(TEMP.resolve()))
            exe=stage/'SetupStateChecks.exe'
            build=subprocess.run([str(compiler),'/nologo','/codepage:65001','/target:exe','/platform:x64',
                                  '/out:'+str(exe),'/reference:System.Web.Extensions.dll',
                                  str(APP/'SetupEnv.cs'),str(APP/'validate_setup_state.cs')],capture_output=True)
            self.assertEqual(build.returncode,0,(build.stdout+build.stderr).decode('utf8','replace'))
            result=subprocess.run([str(exe),str(stage/'fake-install'),APP_VERSION],capture_output=True,timeout=30)
            output=(result.stdout+result.stderr).decode('utf8','replace')
            self.assertEqual(result.returncode,0,output)
            self.assertIn('SCENARIOS=14',output)
            report=APP.parents[1]/'temp/installer-state-validation.txt'
            report.parent.mkdir(exist_ok=True)
            report.write_text(output,encoding='utf8')

if __name__=='__main__':
    unittest.main()
