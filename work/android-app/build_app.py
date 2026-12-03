"""Build the Android control app."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from apk_build import APP, OUTPUTS, RUNNER_APK, build_apk


if __name__ == '__main__':
    build_apk(APP, OUTPUTS / RUNNER_APK)
