"""Regression tests for target names with the full runtime point catalog."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image
APP=Path(__file__).parent
ROOT=APP.parents[1]
sys.path[:0]=[str(APP),str(ROOT/'work/mumu')]
os.environ['TEMP']=os.environ['TMP']=str(ROOT/'temp')
from campus_profiles import load_profile
from checkpoint_calibration import load_points
from vision_runner import OCR, checkpoint_label, read_checkpoint

class CheckpointLabelTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(dir=ROOT/'temp')
        self.data=Path(self.temporary.name)
        self.profile=load_profile(APP,'shgs-jiading')
        load_points(APP,self.data,self.profile)

    def tearDown(self):
        self.temporary.cleanup()

    def test_west_three_is_unique_with_the_full_runtime_catalog(self):
        self.assertIn('3号点',self.profile['checkpoint_catalog'])
        self.assertIn('西3号点',self.profile['checkpoint_catalog'])
        self.assertEqual(checkpoint_label('下 一 个 点 位 ： 西 3 号 点',self.profile),'西3号点')

    def test_task_ordinal_never_competes_with_a_west_address(self):
        for ordinal in range(1,6):
            for point in range(1,6):
                text=f'下一个点位：{ordinal}号点 西{point}号点'
                with self.subTest(ordinal=ordinal,point=point):
                    self.assertEqual(checkpoint_label(text,self.profile),f'西{point}号点')

    def test_distinct_numbered_address_survives_ordinal_removal(self):
        self.assertEqual(checkpoint_label('下一个点位：2号点 3号点',self.profile),'3号点')
        self.assertEqual(checkpoint_label('固定点 2号点',self.profile),'2号点')

    def test_sequence_alone_and_bare_number_are_not_addresses(self):
        for text in ('下一个点位：3号点','3号点','下一个点位：1号点'):
            self.assertIsNone(checkpoint_label(text,self.profile))

    def test_different_explicit_addresses_remain_ambiguous(self):
        self.assertIsNone(checkpoint_label('西3号点 / 西5号点',self.profile))
        self.assertIsNone(checkpoint_label('下一个点位：1号点 3号点/5号点',self.profile))

    def test_short_names_do_not_match_longer_digits_or_foreign_addresses(self):
        for text in ('下一个点位：1号点 操场10','下一个点位：1号点 田径场5号点','下一个点位：1号点 西13号点'):
            self.assertIsNone(checkpoint_label(text,self.profile))

    def test_north_address_five_can_be_the_third_task(self):
        profile=load_profile(APP,'shmcvc-north')
        load_points(APP,self.data,profile)
        self.assertEqual(checkpoint_label('下一个点位：3号点 田径场5号点',profile),'田径场5号点')

    def test_reported_and_actual_runtime_frames_resolve_west_three(self):
        reader=OCR(APP/'ocr_worker.ps1')
        try:
            for filename in ('west3-user.png','west3-runtime.png'):
                with self.subTest(filename=filename), Image.open(APP/'testdata/jiading'/filename) as frame:
                    result=read_checkpoint(frame,reader,self.profile,self.data)
                    self.assertEqual(result['observed_name'],'西3号点')
                    self.assertEqual(result['name'],'西3号点')
                    self.assertEqual(result['reason'],'known')
        finally:
            reader.close()

if __name__=='__main__':
    unittest.main()
