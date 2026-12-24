import os
import sys
import tempfile
from pathlib import Path

os.environ['OFISNAZORAT_DATA'] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from datetime import datetime
from core.db import DB
from core.worktime import *
import tempfile as tf
def mk():
    db=DB(tf.mktemp());db.set('lunch_on',True);e=db.save_employee({'first':'Ali','last':'V'});ev=[]
    k=TimeKeeper(db);k.on_event=lambda i,kd,t,em:ev.append(kd);return db,e,k,ev
T=lambda h,m=0,s=0,d=23:datetime(2026,12,d,h,m,s).timestamp()
def run(k,e,a,b,pc,phone=False,step=1,cam=1):
    t=a
    while t<b:
        if pc is not None:k.observe(e,pc,phone,cam,t)
        k.tick(t);t+=step
def test_flow():
    db,e,k,ev=mk()
    run(k,e,T(8,55),T(8,56),False)          # keldi, yuribdi
    run(k,e,T(8,56),T(10),True)             # ishladi 64m
    run(k,e,T(10),T(10,20),False)           # 20m idle -> ogohlantirish
    s=k.status(e,T(10,19,59));assert s['state']=='idle' and abs(s['timer']-1199)<3
    run(k,e,T(10,20),T(10,50),None)         # yo'q 30m
    assert k.status(e,T(10,49))['state']=='away'
    run(k,e,T(10,50),T(11,50),True)
    run(k,e,T(11,50),T(11,50,6),False)      # 6s qisqa turish - hisobga olinmaydi
    run(k,e,T(11,50,6),T(12),True)
    k.stop();r=day_report(db,e,'2026-12-23')
    assert abs(r['work']-(64+70)*60)<10,r
    assert abs(r['idle']-21*60)<10 and abs(r['away']-1800)<10 and r['nodata']==0
    assert r['first']==T(8,55) and abs(r['last']-T(12))<2
    assert ev==['arrive','idle','left','back']
def test_lunch_late_midnight_gap():
    db,e,k,ev=mk()
    run(k,e,T(9,30),T(9,40),True);assert ev[0]=='late'
    t=T(12,55);run(k,e,t,T(13,10),False)    # 3s15m tanaffus: dastur ishlamagan
    k.stop();r=day_report(db,e,'2026-12-23')
    assert abs(r['nodata']-(T(12,55)-T(9,40)))<5 and r['away']<5
    assert abs(r['lunch']-600)<15 and abs(r['idle']-300)<15
    run(k,e,T(23,50),T(0,10,0,24),True);k.stop()
    a,b=day_report(db,e,'2026-12-23'),day_report(db,e,'2026-12-24')
    assert abs(b['work']-600)<3 and b['first']==T(0,0,0,24) and abs(a['work']-1200)<5
def test_two_cams_phone_status_totals():
    db,e,k,ev=mk()
    t=T(9)
    while t<T(9,10):
        k.observe(e,False,False,1,t);k.observe(e,True,False,2,t);k.tick(t);t+=1
    assert k.status(e,t)['state']=='work' and abs(k.status(e,t)['today']['work']-600)<3
    run(k,e,t,t+60,True,phone=True)
    s=k.status(e,t+60);assert s['state']=='idle' and s['phone']
    k.stop();k2=TimeKeeper(db);assert abs(k2.status(e,t+61)['today']['work']-600)<3
    run(k2,e,t+120,t+130,True);assert True
