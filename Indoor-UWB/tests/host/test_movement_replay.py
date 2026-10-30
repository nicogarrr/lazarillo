#!/usr/bin/env python3
"""Headless full replay regression using synthetic data. Requires sklearn."""
import os,sys,tempfile,pathlib,contextlib,io
os.environ['MPLBACKEND']='Agg'
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/'replay'))
from movement_replay import UWBHexagonReplaySystem
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d)/'capture.csv'
 p.write_text('timestamp,x,y,tag_id,fix_valid\n2026-01-01 00:00:01,1,1,1,true\nbad,99,99,1,true\n2026-01-01 00:00:02,9,9,1,false\n2026-01-01 00:00:03,2,2,1,true\n2026-01-01 00:00:04,3,2,1,true\n')
 with contextlib.redirect_stdout(io.StringIO()) as log:r=UWBHexagonReplaySystem(str(p))
 assert len(r.original_df)==3 and r.original_df.z.isna().all()
 assert 'ESTIMATED' in log.getvalue()
 r.use_kalman_filter=True
 r.apply_advanced_filtering()
 first=r.df[['x','y']].to_numpy().copy()
 r.apply_advanced_filtering()
 import numpy as np
 np.testing.assert_allclose(first,r.df[['x','y']].to_numpy(),atol=1e-10)
 r.update_frame(20)
 if os.getenv('REPLAY_TEST_PNG'):r.fig.savefig(os.environ['REPLAY_TEST_PNG'])
 p.write_text('timestamp,x,y,tag_id\n2026-01-01 00:00:01,1,1,1\n2026-01-01 00:00:02,2,2,2\n')
 try:
  with contextlib.redirect_stdout(io.StringIO()):UWBHexagonReplaySystem(str(p))
 except SystemExit as e:assert e.code==1
 else:raise AssertionError('mixed tag CSV accepted')
print('FULL REPLAY synthetic PASS')
