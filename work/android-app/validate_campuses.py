"""Offline campus and rule-boundary tests. Does not connect to an emulator."""
import sys, json, os, tempfile, threading, unittest, http.client
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch, Mock
APP=Path(__file__).parent
ROOT=APP.parents[1]
sys.path[:0]=[str(APP),str(ROOT/'work/mumu')]
from campus_profiles import load_profile, matches_record, selected_campus, record_dir, require_route
from bridge_server import Bridge, make_handler
from runner_engine import Runner, meets_rules, qualified
from checkpoint_calibration import load_points, catalog
from vision_runner import read_checkpoint
from http.server import ThreadingHTTPServer
from PIL import Image

class CampusTests(unittest.TestCase):
 def setUp(self):
  (ROOT/'temp').mkdir(exist_ok=True)
  self.tmp=tempfile.TemporaryDirectory(dir=ROOT/'temp');self.data=Path(self.tmp.name)
  self.north=load_profile(APP,'shmcvc-north');self.legacy=load_profile(APP,'shgs-jiading')
 def tearDown(self):self.tmp.cleanup()
 def bridge(self):return Bridge(ROOT,self.data,APP)
 def test_exact_user_rule_boundaries(self):
  for pace in (3.5,10.0):
   for cadence in (50,300):self.assertTrue(meets_rules({'distance_km':2.,'pace_min':pace,'cadence':cadence},self.north))
 def test_invalid_distance_pace_and_cadence_rejected(self):
  good={'distance_km':2.1,'pace_min':5.,'cadence':120}
  for key,bad in [('distance_km',1.999),('pace_min',3.49),('pace_min',10.001),('cadence',49),('cadence',301)]:
   with self.subTest(key=key,bad=bad):self.assertFalse(meets_rules({**good,key:bad},self.north))
  self.assertTrue(qualified(good,self.north))
 def test_fresh_default_and_upgrade_keep_separate_campus(self):
  self.assertEqual(selected_campus(APP,self.data),'shmcvc-north')
  (self.data/'last-result.json').write_text('{}')
  self.assertEqual(selected_campus(APP,self.data),'shgs-jiading')
 def test_north_has_five_own_names_and_no_jiading_gps(self):
  self.assertEqual(len(self.north['checkpoints']),5)
  self.assertEqual(set(catalog(APP,self.north)['points']),set(self.north['checkpoints']))
  self.assertNotEqual(self.north['seed_wgs84'],self.legacy['seed_wgs84'])
  self.assertNotEqual(self.north['graph_asset'],self.legacy['graph_asset'])
  self.assertEqual(self.north['open_hour'],None)
 def test_incomplete_profile_rejected_before_device_creation(self):
  with patch('runner_engine.load_profile',return_value={**self.north,'route_ready':False,'setup_message':'缺少校准资料'}),patch('runner_engine.MuMu',side_effect=AssertionError('must not create device')):
   with self.assertRaisesRegex(RuntimeError,'缺少'):Runner(APP,self.data,lambda **v:None,threading.Event(),'shmcvc-north')
 def test_start_resume_and_auto_block_without_movement(self):
  b=self.bridge();b.profile={**b.profile,'route_ready':False}
  with patch.object(b,'environment',side_effect=AssertionError('must not prepare emulator')):
   for options in ({},{'resume':True},{'automatic':True},{'new_attempt':True}):
    self.assertEqual(b.start(**options)['reason'],'campus_setup_required')
  self.assertIsNone(b.thread);self.assertFalse((b.record_data/'active-run.json').exists())
 def test_north_state_shows_exact_school_rules_and_setup(self):
  b=self.bridge();s=b.snapshot()
  self.assertEqual(s['phase'],'idle');self.assertEqual(s['campus_id'],'shmcvc-north')
  self.assertIn('北校区',s['school']);self.assertIn('50–300',s['rules_summary']);self.assertTrue(s['profile_ready'])
  self.assertEqual(len(s['campuses']),2);self.assertFalse(s['can_resume'])
 def test_switch_preserves_each_campus_files_and_connection(self):
  b=self.bridge();token=b.token
  b.update(detail='北校区记录')
  north_state=b.record_data/'state.json';north_bytes=north_state.read_bytes()
  with patch.object(b.m,'adb',return_value=b''):
   b.select_campus('shgs-jiading');b.update(detail='嘉定校区记录')
   self.assertEqual(north_state.read_bytes(),north_bytes)
   b.select_campus('shmcvc-north')
  self.assertEqual(b.token,token);self.assertEqual(b.record_data,record_dir(self.data,'shmcvc-north'))
  self.assertNotIn('嘉定校区记录',''.join(b.snapshot()['logs']))
 def test_switch_blocked_by_active_original_record(self):
  b=self.bridge()
  with patch.object(b.m,'adb',return_value=b'ActivityRecord{abc u0 run.xbud.android/.mvp.ui.sport.run.RunAdvancedActivity t1}'):
   with self.assertRaisesRegex(ValueError,'仍有运动记录'):b.select_campus('shgs-jiading')
  self.assertEqual(b.campus_id,'shmcvc-north');self.assertFalse((self.data/'selected-campus.json').exists())
 def test_switch_does_not_restore_yesterdays_paused_state(self):
  bridge = self.bridge()
  state_file = self.data / 'state.json'
  state_file.write_text(json.dumps({
   'phase': 'paused', 'action': 'open-app', 'metrics': {'distance_km': .4},
  }), encoding='utf8')
  yesterday = (datetime.now() - timedelta(days=1)).timestamp()
  os.utime(state_file, (yesterday, yesterday))
  with patch.object(bridge.m, 'adb', return_value=b''):
   state = bridge.select_campus('shgs-jiading')
  self.assertEqual(state['phase'], 'idle')
  self.assertFalse(state['can_resume'])
 def test_switch_blocked_while_worker_alive(self):
  b=self.bridge();b.thread=Mock();b.thread.is_alive.return_value=True
  with self.assertRaisesRegex(ValueError,'正在进行'):b.select_campus('shgs-jiading')
 def test_failed_device_check_cannot_abandon_saved_run(self):
  b=self.bridge();(self.data/'active-run.json').write_text('{}')
  with patch.object(b.m,'adb',side_effect=RuntimeError('offline')):
   with self.assertRaisesRegex(ValueError,'无法核对'):b.select_campus('shgs-jiading')
 def test_legacy_identity_never_matches_north(self):
  for record in ({},{'school':self.legacy['school']},{'campus_id':'shgs-jiading','school':self.legacy['school']}):
   self.assertFalse(matches_record(record,self.north));self.assertTrue(matches_record(record,self.legacy))
  self.assertFalse(matches_record({'campus_id':'shmcvc-north','school':self.legacy['school']},self.north))
 def test_cross_campus_calibration_cache_is_not_loaded(self):
  wrong={'campus_id':'shgs-jiading','school':self.north['school'],'app_version':self.north['version'],'points':{'操场1':{'verified_name':'操场1','spread_m':0.,'independent_error_m':0.,'coordinate':self.legacy['seed_wgs84']}}}
  (self.data/'calibrated-checkpoints.json').write_text(json.dumps(wrong),encoding='utf8')
  before=dict(self.north['checkpoints']);load_points(APP,self.data,self.north);self.assertEqual(self.north['checkpoints'],before)
 def test_same_name_catalog_cache_requires_matching_campus_identity(self):
  profile=load_profile(APP,'shgs-jiading');old=dict(profile['checkpoints']['操场1'])
  wrong={'campus_id':'shmcvc-north','school':profile['school'],'app_version':profile['version'],'points':{'操场1':{'verified_name':'操场1','spread_m':0.,'independent_error_m':0.,'coordinate':profile['seed_wgs84']}}}
  (self.data/'calibrated-checkpoints.json').write_text(json.dumps(wrong),encoding='utf8')
  load_points(APP,self.data,profile);self.assertEqual(profile['checkpoints']['操场1'],old)
 def test_completed_map_count_comes_from_selected_profile(self):
  profile={**self.legacy,'required_checkpoints':6}
  frame=Image.new('RGB',(900,1600),'white')
  with patch('vision_runner.passed_markers',return_value=[{}]*5):
   self.assertFalse(read_checkpoint(frame,None,profile,self.data)['all_passed'])
  with patch('vision_runner.passed_markers',return_value=[{}]*6):
   self.assertTrue(read_checkpoint(frame,None,profile,self.data)['all_passed'])
 def test_unknown_campus_cannot_write_selection_or_escape_directory(self):
  b=self.bridge()
  for bad in ('../../elsewhere','south',''):
   with self.assertRaises(ValueError):b.select_campus(bad)
  self.assertFalse((self.data/'selected-campus.json').exists())
 def test_campus_endpoint_requires_existing_connection_token(self):
  b=self.bridge();server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(b));worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
  try:
   body=json.dumps({'campus_id':'shgs-jiading'})
   with patch.object(b.m,'adb',return_value=b''):
    for token,code in (('',401),(b.token,200)):
     c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
     c.request('POST','/campus',body,{'X-Xbud-Token':token});r=c.getresponse();self.assertEqual(r.status,code);r.read();c.close()
   self.assertEqual(b.campus_id,'shgs-jiading')
  finally:server.shutdown();server.server_close()

class NorthGeometryTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(dir=ROOT/'temp');self.data=Path(self.tmp.name)
  self.profile=load_profile(APP,'shmcvc-north')
 def tearDown(self):self.tmp.cleanup()
 def test_gcj_conversion_roundtrip_and_north_up_orientation(self):
  import numpy as np
  from north_survey import gcj_to_wgs,control_matrix,survey_point
  from mumu_bridge import gcj02,distance
  left={'longitude':121.32658012,'latitude':30.72039867};right={'longitude':121.32735705,'latitude':30.72060777}
  a,b=gcj_to_wgs(left),gcj_to_wgs(right)
  for original,converted in ((left,a),(right,b)):
   lon,lat=gcj02(converted['longitude'],converted['latitude']);self.assertAlmostEqual(lon,original['longitude'],places=9);self.assertAlmostEqual(lat,original['latitude'],places=9)
  matrix=control_matrix([300.,1524.],[923.,1327.],a,b)
  self.assertLess(np.linalg.det(matrix),0)
  self.assertLess(distance(survey_point([923,1327],[300,1524],a,matrix),b),.01)
  self.assertGreater(survey_point([300,1424],[300,1524],a,matrix)['latitude'],a['latitude'])
  self.assertLess(abs(np.linalg.norm(matrix[:,0])*416/50-1),.02)
 def test_all_five_have_independent_original_map_proofs(self):
  proofs=json.loads((APP/'assets/campuses/shmcvc-north/evidence/point-proofs.json').read_text(encoding='utf8'))
  self.assertEqual(set(proofs),set(self.profile['checkpoints']))
  for name,proof in proofs.items():
   self.assertEqual(proof['verified_name'],name);self.assertEqual(proof['verified_from'],'original_app_map')
   self.assertLessEqual(proof['spread_m'],3);self.assertLessEqual(proof['independent_error_m'],3)
   self.assertEqual(proof['coordinate'],self.profile['checkpoints'][name])
 def test_graph_routes_all_targets_and_never_adds_field_chords(self):
  from checkpoint_calibration import graph_for
  from mumu_bridge import distance
  road=graph_for(APP,self.profile)
  self.assertEqual(catalog(APP,self.profile)['field_order'],[])
  self.assertTrue(all(not k.startswith('checkpoint_') for k in road.nodes))
  for start in self.profile['checkpoints'].values():
   for end in self.profile['checkpoints'].values():
    _,stats=road.route(start,end,max_snap=12);self.assertLessEqual(stats['target_road_gap_m'],12)
  loop=self.profile['loop_waypoints'];total=0
  for a,b in zip(self.profile['distance_loop'],self.profile['distance_loop'][1:]+self.profile['distance_loop'][:1]):
   _,stats=road.route(loop[a],loop[b],max_snap=12);total+=stats['distance_m']
  self.assertGreater(total,350);self.assertLess(total,600)
 def test_profile_scoped_names_do_not_confuse_sequence_with_address(self):
  from vision_runner import checkpoint_label
  self.assertEqual(checkpoint_label('下一个点位：3号点 田径场5号点',self.profile),'田径场5号点')
  self.assertIsNone(checkpoint_label('下一个点位：3号点',self.profile))
  self.assertIsNone(checkpoint_label('固定点 操场1',self.profile))
  self.assertIsNone(checkpoint_label('固定点 篮球架 田径场旗杆处',self.profile))
 def test_five_user_frames_read_names_and_distinct_sequence_progress(self):
  from vision_runner import OCR,read_checkpoint
  ocr=OCR(APP/'ocr_worker.ps1')
  try:
   for number,(file,name) in enumerate(zip(('preparation','point2','point3','point4','point5'),('田径场司令台','田径场锤炼意志','田径场5号点','篮球架','田径场旗杆处'))):
    with self.subTest(file=file):
     value=read_checkpoint(Image.open(APP/'testdata/north'/f'{file}.png'),ocr,self.profile,self.data)
     self.assertEqual(value['name'],name);self.assertEqual(value['passed'],number);self.assertFalse(value['all_passed'])
  finally:ocr.close()
 def test_glyph_template_rejects_blank_and_unrelated_popup_labels(self):
  from vision_runner import window_template_name
  original=Image.open(APP/'testdata/north/point4.png').crop((155,550,260,597))
  self.assertEqual(window_template_name(original,self.profile),'篮球架')
  self.assertIsNone(window_template_name(Image.new('RGB',(105,47),'black'),self.profile))
  unrelated=Image.open(APP/'testdata/north/point3.png').crop((252,500,356,548))
  self.assertIsNone(window_template_name(unrelated,self.profile))
 def test_resume_cannot_attach_legacy_record_to_north(self):
  b=Bridge(ROOT,self.data,APP)
  b.update(phase='paused',action='open-app',metrics={'distance_km':.4,'elapsed':'00:02:00'})
  (b.record_data/'active-run.json').write_text(json.dumps({'campus_id':'shgs-jiading','school':'上海工商职业技术学院·嘉定校区'}),encoding='utf8')
  self.assertEqual(b.start(resume=True)['reason'],'record_context_mismatch');self.assertIsNone(b.thread)
 def test_unclear_north_preparation_target_never_presses_start(self):
  import runner_engine
  from runner_engine import HOME,PREP
  r=Runner(APP,self.data,lambda **v:None,threading.Event(),'shmcvc-north')
  class Device:
   stage=HOME
   def activity(self):return self.stage
   def adb(self,*args,**kw):return b'device' if args==('get-state',) else b''
   def read_ui(self,full=False):
    return {'package':'run.xbud.android','nodes':[{'id':'tvDistance','text':'17'},{'text':'学分跑'}]}
   def location(self,p):pass
   def wait_gps(self,p):return p
   def screenshot(self,p):return Image.new('RGB',(900,1600),'white')
  r.m=Device();r.wait=lambda seconds:None;r._tap_home_run_entry=lambda ui:setattr(r.m,'stage',PREP)
  clicks=[]
  def click(ui,key):clicks.append(key);return True
  r.click_id=click
  with patch.object(runner_engine,'OCR',return_value=Mock()),patch.object(runner_engine,'read_checkpoint',return_value={'observed_name':None,'name':None,'all_passed':False,'passed':0}):
   with self.assertRaisesRegex(RuntimeError,'未开始运动'):r.prepare()
  self.assertNotIn('btnStart',clicks);self.assertFalse(r.start_requested);self.assertFalse(r.started)
 def test_current_mumu_activity_output_and_ad_close_are_supported(self):
  from mumu_bridge import MuMu
  m=MuMu()
  with patch.object(m,'adb',return_value=b'  ResumedActivity: ActivityRecord{abc u0 run.xbud.android/.mvp.ui.other.MainActivity t5}'):
   self.assertEqual(m.activity(),'run.xbud.android/.mvp.ui.other.MainActivity')
  r=Runner(APP,self.data,lambda **v:None,threading.Event())
  ui={'package':'run.xbud.android','nodes':[{'id':'beizi_interstitial_ad_close_container_rl','bounds':[10,10,30,30]}]}
  with patch.object(r.m,'read_ui',return_value=ui),patch.object(r,'tap') as tap:
   self.assertTrue(r._dismiss_blocking_ui('run.xbud.android/com.beizi.ad.v2.activity.BeiZiNewInterstitialActivity'))
   tap.assert_called_once_with(20,20)

class WallAndStabilityTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(dir=ROOT/'temp');self.data=Path(self.tmp.name)
  self.legacy=load_profile(APP,'shgs-jiading')
 def tearDown(self):self.tmp.cleanup()
 def test_jiading_stadium_wall_blocks_direct_crossings_and_routes_via_east_gate(self):
  from checkpoint_calibration import graph_for
  from campus_vision import east_north
  from mumu_bridge import distance
  rg=graph_for(APP,self.legacy)
  self.assertGreater(len(rg.wall_segments),0)
  points={'seed':self.legacy['seed_wgs84'],**self.legacy['checkpoints']}
  for k1,p1 in points.items():
   for k2,p2 in points.items():
    if k1==k2:continue
    path,_=rg.route(p1,p2,max_snap=35)
    for a,b in zip(path,path[1:]):
     self.assertFalse(rg.crosses_wall(east_north(rg.origin,a),east_north(rg.origin,b)),f'Wall crossing on {k1}->{k2}')
  # Seed (outside) to 操场4 (inside) must enter through East Gate (inner_e)
  path,stats=rg.route(self.legacy['seed_wgs84'],self.legacy['checkpoints']['操场4'],max_snap=35)
  inner_e=rg.nodes['inner_e']
  self.assertTrue(any(distance(p,inner_e)<1.0 for p in path))
  self.assertGreater(stats['distance_m'],200)
  # Distance loop stays cleanly on the oval track without crossing the wall
  loop=self.legacy['distance_loop'];wp=self.legacy['loop_waypoints'];loop_dist=0.
  for a,b in zip(loop,loop[1:]+loop[:1]):
   lpath,lstats=rg.route(wp[a],wp[b],max_snap=12);loop_dist+=lstats['distance_m']
   for p1,p2 in zip(lpath,lpath[1:]):
    self.assertFalse(rg.crosses_wall(east_north(rg.origin,p1),east_north(rg.origin,p2)))
  self.assertGreater(loop_dist,300);self.assertLess(loop_dist,450)
 def test_wall_includes_corners_and_overlap(self):
  from campus_routes import _segments_intersect as hits
  for a,b in [((0,0),(0,1)),((-1,1),(1,-1)),((1,0),(4,0))]:
   self.assertTrue(hits(a,b,(0,0),(2,0)))
  self.assertFalse(hits((3,0),(4,0),(0,0),(2,0)))
 def test_jiading_gate_and_street_turns(self):
  from checkpoint_calibration import graph_for
  from mumu_bridge import distance
  rg=graph_for(APP,self.legacy)
  cp=self.legacy['checkpoints']
  gate=rg.nodes['inner_e']
  from mumu_bridge import gcj02
  lon,lat=gcj02(gate['longitude'],gate['latitude'])
  self.assertAlmostEqual(lon,121.18063563,places=7)
  self.assertAlmostEqual(lat,31.35696590,places=7)
  self.assertTrue(rg.crosses_wall(rg.xy['gate_road'],rg.xy['track_10']))
  self.assertFalse(rg.crosses_wall(rg.xy['inner_e'],rg.xy['track_8']))
  for a in [self.legacy['seed_wgs84'],cp['西1号点'],cp['西3号点'],cp['西5号点']]:
   for b in [cp['操场1'],cp['操场4'],cp['操场5']]:
    for start,end in [(a,b),(b,a)]:
     path,_=rg.route(start,end)
     self.assertEqual(sum(distance(q,gate)<0.1 for q in path),1)
  for a,b,via in [('n2','cross_e','main'),('n_e','cross_e','gate_road'),('w3','west_turn','west_mid'),('east1','east_junction','e_branch')]:
   path,_=rg.route(rg.nodes[a],rg.nodes[b])
   self.assertTrue(any(distance(q,rg.nodes[via])<0.1 for q in path))
   self.assertFalse(any(distance(q,gate)<0.1 for q in path))
 def test_road_graph_rejects_edge_crossing_wall(self):
  from campus_routes import RoadGraph
  bad={'nodes':{'a':{'longitude':121.174,'latitude':31.358},'b':{'longitude':121.176,'latitude':31.358}},
       'edges':[['a','b']],
       'walls':[[{'longitude':121.175,'latitude':31.357},{'longitude':121.175,'latitude':31.359}]]}
  with self.assertRaisesRegex(ValueError,'wall'):RoadGraph(bad)
 def test_prepare_recovers_from_prep_page_back_to_home(self):
  import runner_engine
  from runner_engine import HOME,PREP,ACTIVE
  class BackablePrepDevice:
   def __init__(self):self.stage='prep';self.backs=0
   def activity(self):return {'home':HOME,'prep':PREP,'active':ACTIVE}[self.stage]
   def grant_permissions(self,*args):pass
   def screen_size(self):return (900,1600)
   def location(self,p):pass
   def wait_gps(self,p):return p
   def screenshot(self,p=None):
    im=Image.new('RGB',(900,1600),'white')
    if p:im.save(p)
    return im
   def adb(self,*args,**kw):
    if args==('get-state',):return b'device'
    if args==('shell','input','keyevent','4') and self.stage=='prep':
     self.backs+=1;self.stage='home'
    elif args[:3]==('shell','input','tap'):
     if self.stage=='home':self.stage='prep'
     elif self.stage=='prep' and int(args[-1])>1000:self.stage='active'
    return b''
   def read_ui(self,full=False):
    if self.stage=='home':return {'package':'run.xbud.android','nodes':[{'id':'tvDistance','text':'8'},{'id':'btnMiddle','bounds':[400,1400,500,1500]}]}
    if self.stage=='prep':return {'package':'run.xbud.android','nodes':[{'text':'学分跑','bounds':[300,40,500,80]},{'id':'btnStart','bounds':[300,1300,600,1400]}]}
    return {'package':'run.xbud.android','nodes':[]}
  r=Runner(APP,self.data,lambda **v:None,threading.Event(),'shgs-jiading',mumu=BackablePrepDevice(),ocr=Mock())
  r.wait=lambda s:None
  with patch.object(runner_engine,'read_checkpoint',return_value={'name':'操场4','observed_name':'操场4','all_passed':False,'passed':0,'reason':'known'}):
   r.prepare()
  self.assertEqual(r.m.backs,1);self.assertEqual(r.before_count,8);self.assertTrue(r.started);self.assertEqual(r.m.stage,'active')
 def test_distance_loop_at_exact_waypoint_does_not_crash(self):
  import runner_engine
  from runner_engine import ACTIVE,HOME
  wp=self.legacy['loop_waypoints'][self.legacy['distance_loop'][0]]
  class LoopDevice:
   def __init__(self):self.stage='active';self.fix=wp
   def gps(self):return self.fix
   def activity(self):return HOME if self.stage=='home' else ACTIVE
   def screenshot(self,p=None):
    im=Image.new('RGB',(900,1600),'white')
    if p:im.save(p)
    return im
   def adb(self,*args,**kw):
    if 'swipe' in args:self.stage='qualification'
    elif args[-3:]==('tap','55','1324') and self.stage=='active':self.stage='controls'
    elif args[-3:]==('tap','450','1307'):self.stage='paused'
    elif args[-3:]==('tap','230','1534'):self.stage='saved'
    elif args[-2:]==('keyevent','4'):self.stage='home'
    return b''
   def read_ui(self,full=False):
    if self.stage=='qualification':return {'package':'run.xbud.android','nodes':[{'text':'本次跑步已满足所有要求！'},{'text':'结束运动','bounds':[24,1498,438,1568]}]}
    if self.stage=='home':return {'package':'run.xbud.android','nodes':[{'id':'tvDistance','text':'5'}]}
    if not hasattr(self,'_calls'):self._calls=0
    self._calls+=1
    d='1.02' if self._calls==1 else '1.15'
    nodes=[{'id':'tvDistance','text':d},{'id':'tvTime','text':'00:06:10'},{'id':'tvSpeed','text':"5'20\""},{'id':'tvStep','text':'70'}]
    if self.stage=='paused':nodes.append({'text':'继续'})
    return {'package':'run.xbud.android','nodes':nodes}
  class MiniMotion:
   def __init__(self,*a):self.wanted=wp;self.arrived=True;self.error=None;self.heartbeat=0;self.stop=threading.Event();self.routes=[]
   def set_route(self,pts):self.routes.append(pts);self.wanted=pts[-1];self.arrived=True
   def start(self):pass
   def close(self):self.stop.set()
  events=[];r=Runner(APP,self.data,lambda **v:events.append(v),threading.Event(),'shgs-jiading',mumu=LoopDevice(),ocr=Mock())
  r.prepare=lambda:(setattr(r,'before_count',4),setattr(r,'started',True),setattr(r,'start_requested',True))
  clock=[0.]
  def fake_wait(s):
   r.check_cancel();clock[0]+=6.
  r.wait=fake_wait
  with patch.object(runner_engine,'Motion',MiniMotion),patch.object(runner_engine,'read_checkpoint',return_value={'name':None,'all_passed':True,'passed':5}),patch.object(runner_engine.time,'monotonic',side_effect=lambda:clock[0]),patch.object(runner_engine,'datetime') as dt:
   dt.now.return_value=datetime(2026,12,21,12);r.run()
  self.assertEqual(events[-1]['phase'],'completed')
 def test_ocr_close_is_idempotent_and_retries_once_on_timeout(self):
  import io
  from vision_runner import OCR
  fake_script=self.data/'ocr_worker.ps1';fake_script.write_text('',encoding='utf8')
  class FakeProc:
   def __init__(self,lines):
    self.stdin=io.StringIO();self.stdout=io.StringIO(''.join(lines));self._rc=None
   def poll(self):return self._rc
   def terminate(self):self._rc=0
   def kill(self):self._rc=0
   def wait(self,timeout=None):return 0
  procs=[]
  def spawn(cmd,**kw):
   if not procs:p=FakeProc([]) # EOF immediately triggers respawn retry
   else:p=FakeProc([json.dumps({'ok':True,'text':'西3号点','lines':[]})+'\n'])
   procs.append(p);return p
  with patch('vision_runner.subprocess.Popen',side_effect=spawn):
   ocr=OCR(fake_script)
   res=ocr.read(APP/'assets/ocr-check.png')
   self.assertEqual(res['text'],'西3号点')
   self.assertEqual(len(procs),2)
   ocr.close();ocr.close()
 def test_bootstrap_accepts_port_flag(self):
  import subprocess
  res=subprocess.run([sys.executable,'-B',str(APP/'bootstrap.py'),'--help'],capture_output=True,text=True,encoding='utf8')
  self.assertEqual(res.returncode,0,res.stderr)
  self.assertIn('--port',res.stdout)
 def test_bootstrap_cleanup_removes_old_versions_and_preserves_current_and_data(self):
  import stat, bootstrap
  runner=self.data/'Runner'
  cur=runner/bootstrap.APP_VERSION
  old100=runner/'1.0.0';old1313=runner/'1.3.13';old1314=runner/'1.3.14'
  data_dir=runner/'data';temp_dir=runner/'temp';notes_dir=runner/'notes'
  for d in (old100,old1313,old1314,data_dir,temp_dir,notes_dir):d.mkdir(parents=True)
  ro=old1314/'ro.txt';ro.write_text('ro',encoding='utf8');ro.chmod(stat.S_IREAD)
  (data_dir/'state.json').write_text('{}',encoding='utf8')
  # Without current runtime/app present, cleanup must refuse to delete anything.
  skipped=bootstrap.cleanup_old_versions(self.data,bootstrap.APP_VERSION)
  self.assertEqual(skipped['removed'],[])
  self.assertTrue(old1313.exists())
  # Once current version is complete, old versions are removed and everything else preserved.
  (cur/'runtime').mkdir(parents=True);(cur/'app').mkdir(parents=True)
  (cur/'runtime/pythonw.exe').write_bytes(b'');(cur/'app/bridge_server.py').write_text('',encoding='utf8')
  res=bootstrap.cleanup_old_versions(self.data,bootstrap.APP_VERSION)
  self.assertEqual(res['removed'],['1.0.0','1.3.13','1.3.14'])
  self.assertFalse(old100.exists());self.assertFalse(old1313.exists());self.assertFalse(old1314.exists())
  self.assertTrue(cur.exists());self.assertTrue((data_dir/'state.json').exists())
  self.assertTrue(temp_dir.exists());self.assertTrue(notes_dir.exists())
 def test_bridge_startup_cleanup_waits_for_completed_install(self):
  import bootstrap, bridge_server, mumu_bridge
  cur_app=self.data/'Runner'/bridge_server.APP_VERSION/'app'
  data_dir=self.data/'Runner'/'data'
  cur_app.mkdir(parents=True);data_dir.mkdir(parents=True)
  called=threading.Event()
  def fake_cleanup(root,ver):
   called.set();return {'removed':[]}
  class FakeMuMu:
   def __init__(self,mumu_root=None):self.android_user=0;self.user_serial=0
  with patch.object(mumu_bridge,'MuMu',FakeMuMu),patch.object(bridge_server,'selected_campus',return_value='shgs-jiading'),patch.object(bridge_server,'load_profile',side_effect=lambda *a:dict(self.legacy)),patch.object(bootstrap,'cleanup_old_versions',side_effect=fake_cleanup) as mock_clean:
   # Missing installation-result.json must not trigger cleanup.
   bridge_server.Bridge(self.data,data_dir,app=cur_app)
   self.assertFalse(called.wait(0.08));mock_clean.assert_not_called()
   # Old version report must not trigger cleanup.
   (data_dir/'installation-result.json').write_text(json.dumps({'installed':True,'version':'1.3.14'}),encoding='utf8')
   bridge_server.Bridge(self.data,data_dir,app=cur_app)
   self.assertFalse(called.wait(0.08));mock_clean.assert_not_called()
   # Completed install for APP_VERSION must trigger cleanup.
   (data_dir/'installation-result.json').write_text(json.dumps({'installed':True,'version':bridge_server.APP_VERSION}),encoding='utf8')
   bridge_server.Bridge(self.data,data_dir,app=cur_app)
   self.assertTrue(called.wait(1.0))
   mock_clean.assert_called_once_with(self.data,bridge_server.APP_VERSION)
 def test_pause_and_finally_survive_ui_reader_failure(self):
  from runner_engine import ACTIVE
  class BrokenUiDevice:
   def __init__(self):self.taps=[]
   def activity(self):return ACTIVE
   def screen_size(self):return (900,1600)
   def read_ui(self,full=False):raise RuntimeError('ui-reader disconnected')
   def screenshot(self,p=None):raise RuntimeError('screencap failed')
   def adb(self,*args,**kw):
    if args[:3]==('shell','input','tap'):self.taps.append((int(args[3]),int(args[4])))
    return b''
  dev=BrokenUiDevice();ocr=Mock()
  r=Runner(APP,self.data,lambda **v:None,threading.Event(),'shgs-jiading',mumu=dev,ocr=ocr)
  r.ocr=ocr;r._owns_ocr=True;r.started=True
  def boom():
   r.started=True;raise RuntimeError('original failure')
  r.prepare=boom
  with patch('runner_engine.time.sleep',return_value=None),patch('runner_engine.datetime') as dt:
   dt.now.return_value=datetime(2026,12,21,12)
   with self.assertRaisesRegex(RuntimeError,'original failure'):
    r.run()
  self.assertIn((55,1324),dev.taps)
  self.assertIn((450,1307),dev.taps)
  ocr.close.assert_called_once()
 def test_road_graph_rejects_walled_off_point(self):
  from campus_routes import RoadGraph
  g={
   'nodes':{'a':{'longitude':121.1740,'latitude':31.3580},'b':{'longitude':121.1750,'latitude':31.3580}},
   'edges':[['a','b']],
   'walls':[[
    {'longitude':121.1740,'latitude':31.3590},
    {'longitude':121.1750,'latitude':31.3590},
    {'longitude':121.1750,'latitude':31.3600},
    {'longitude':121.1740,'latitude':31.3600},
    {'longitude':121.1740,'latitude':31.3590},
   ]],
  }
  rg=RoadGraph(g)
  inside={'longitude':121.1745,'latitude':31.3595}
  with self.assertRaisesRegex(ValueError,'wall'):
   rg.project(inside)

class MotionClockTests(unittest.TestCase):
 def simulate(self,durations):
  from runner_engine import Motion
  now=[0.]
  starts=[]
  class Device:
   def shake(self):
    starts.append(now[0])
    now[0]+=durations[len(starts)-1]
  motion=Motion(Device(),3,120)
  def wait(seconds):
   if len(starts)>=len(durations):return True
   now[0]+=seconds
   return False
  motion.stop.wait=wait
  motion._shakes(lambda:now[0])
  self.assertIsNone(motion.error)
  return starts,motion.timing
 def test_overrun_does_not_skip_an_extra_period(self):
  starts,stats=self.simulate([.51]*10)
  self.assertAlmostEqual(starts[-1],4.59)
  self.assertEqual(stats['overruns'],10)
 def test_exact_interval_and_short_calls(self):
  self.assertEqual(self.simulate([.5,.25,.1])[0],[0,.5,1])
 def test_no_backlog_burst_after_stall(self):
  self.assertEqual(self.simulate([2,.1,.1])[0],[0,2,2.5])
 def test_stop_before_first_command(self):
  self.assertEqual(self.simulate([]),([],{}))
 def test_command_error_stops_motion(self):
  from runner_engine import Motion
  dev=Mock()
  dev.shake.side_effect=RuntimeError('failed')
  motion=Motion(dev,3,120)
  motion._shakes()
  self.assertTrue(motion.stop.is_set())
  self.assertIsInstance(motion.error,RuntimeError)

if __name__=='__main__':unittest.main()
