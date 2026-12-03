"""Build the local Android UI reader."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from apk_build import OUTPUTS, READER, READER_APK, build_apk


if __name__ == '__main__':
    build_apk(READER, OUTPUTS / READER_APK)
