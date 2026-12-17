"""Integration tests using an isolated temporary database. No real employee data."""
import unittest, tempfile, pathlib, os, json, datetime
import server as s
from exports import export_report
class SkillBridgeTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();s.DB=pathlib.Path(self.tmp.name)/'test.db';s.init();self.d=s.connect();self.admin=s.one(self.d,'SELECT * FROM users WHERE id=1');self.manager=s.one(self.d,'SELECT * FROM users WHERE id=2');self.emp=s.one(self.d,'SELECT * FROM users WHERE id=7')
 def tearDown(self):self.d.close();self.tmp.cleanup()
 def test_boundaries(self):
  self.assertEqual(s.gap(90,60),30);self.assertEqual(s.gap(70,85),0);self.assertIsNone(s.gap(80,None));self.assertEqual([s.priority(x) for x in [0,10,11,25,26,40,41]],['No gap','Low','Medium','Medium','High','High','Critical'])
 def test_seed_scope(self):
  self.assertTrue(s.checkpw('Sohaib@2026!',self.emp['password']));self.assertFalse(s.checkpw('invalid',self.emp['password']));self.assertEqual(len(s.state(self.d,self.admin)['gaps']),80);self.assertEqual(len(s.state(self.d,self.emp)['gaps']),4);self.assertFalse(s.allowed(self.d,self.emp,8));self.assertFalse(s.allowed(self.d,self.manager,9));
  with self.assertRaises(s.Problem):s.action(self.d,self.emp,{'action':'save','table':'skills'})
 def test_personalized_accounts(self):
  for u,name,email,pw,role in [(self.admin,'Faaiz','faaiz@skillbridge.example','Faaiz@2026!','admin'),(self.manager,'Mustafa Tariq','mustafa.tariq@skillbridge.example','Mustafa@2026!','manager'),(self.emp,'Sohaib Khan','sohaib.khan@skillbridge.example','Sohaib@2026!','employee')]:
   self.assertEqual((u['name'],u['email'],u['role']),(name,email,role));self.assertTrue(s.checkpw(pw,u['password']));self.assertFalse(s.checkpw('SkillBridge2026!',u['password']))
   self.assertEqual(s.state(self.d,u)['me']['name'],name)
  self.assertEqual(self.emp['manager_id'],self.manager['id'])
 def test_demo_upgrade(self):
  from update_demo_accounts import upgrade, ACCOUNTS
  for old,new,name,pw,role in ACCOUNTS:self.d.execute('UPDATE users SET email=?,password=? WHERE email=?',(old,s.hashpw('SkillBridge2026!'),new))
  before=self.d.execute('SELECT count(*) FROM assessment_items').fetchone()[0]
  self.assertEqual(upgrade(self.d),3);self.assertEqual(upgrade(self.d),0)
  self.assertEqual(self.d.execute('SELECT count(*) FROM assessment_items').fetchone()[0],before)
  for old,new,name,pw,role in ACCOUNTS:
   u=s.one(self.d,'SELECT * FROM users WHERE email=?',(new,));self.assertEqual(u['name'],name);self.assertTrue(s.checkpw(pw,u['password']))
 def test_workflow(self):
  d=self.d;u=self.emp;m=self.manager;ratings={'1':60,'2':75,'3':40,'4':85};s.action(d,u,{'action':'assessment','ratings':ratings,'submit':False});aid=d.execute('SELECT max(id) FROM skill_assessments').fetchone()[0];s.action(d,u,{'action':'assessment','id':aid,'ratings':ratings,'submit':True});items=s.rows(d,'SELECT * FROM assessment_items WHERE assessment_id=?',(aid,));s.action(d,m,{'action':'review','id':aid,'ratings':{str(i['id']):i['self_score'] for i in items},'status':'Approved'});g=next(x for x in s.gaps(d,u) if x['skill']=='Java');self.assertEqual((g['gap'],g['priority']),(30,'High'));self.assertTrue(any(c['course_id']==1 for c in s.state(d,u)['recommendations']));req=s.one(d,'SELECT id FROM requests WHERE employee_id=7 AND course_id=1');s.action(d,m,{'action':'approve','id':req['id'],'status':'Approved'});assignment=s.one(d,'SELECT * FROM assignments WHERE employee_id=7 AND course_id=1');aid=assignment['id'];qs=s.rows(d,'SELECT * FROM questions WHERE course_id=1');self.assertEqual(len(qs),20);answers=lambda n:{str(q['id']):q['correct'] if i<n else (q['correct']+1)%4 for i,q in enumerate(qs)};s.action(d,u,{'action':'quiz','id':aid,'kind':'pre','answers':answers(9)})
  for module in s.rows(d,'SELECT id FROM modules WHERE course_id=1'):s.action(d,u,{'action':'module','id':aid,'module_id':module['id']});s.action(d,u,{'action':'module','id':aid,'module_id':module['id']})
  s.action(d,u,{'action':'quiz','id':aid,'kind':'post','answers':answers(16)});x=next(a for a in s.state(d,u)['assignments'] if a['id']==aid);self.assertEqual(x['progress'],100);self.assertEqual(x['status'],'Completed');self.assertEqual([a['score'] for a in x['attempts']],[45,80]);s.action(d,u,{'action':'evaluation','id':aid,'level':1,'ratings':[5,4,5,4,5]});
  with self.assertRaises(s.Problem):s.action(d,m,{'action':'evaluation','id':aid,'level':3,'ratings':[4]*5})
  d.execute('UPDATE assignments SET completed=? WHERE id=?',((datetime.date.today()-datetime.timedelta(days=14)).isoformat(),aid));s.action(d,m,{'action':'evaluation','id':aid,'level':3,'ratings':[4]*5});s.action(d,m,{'action':'evaluation','id':aid,'level':4,'kpi':'Task time','unit':'minutes','baseline':60,'followup':45,'direction':'decrease'});self.assertEqual(len(s.rows(d,'SELECT * FROM evaluations WHERE assignment_id=?',(aid,))),3);self.assertEqual(next(x for x in s.gaps(d,u) if x['skill']=='Java')['current'],60);ratings['1']=85;s.action(d,u,{'action':'assessment','ratings':ratings,'submit':True});new=d.execute('SELECT max(id) FROM skill_assessments').fetchone()[0];items=s.rows(d,'SELECT * FROM assessment_items WHERE assessment_id=?',(new,));s.action(d,m,{'action':'review','id':new,'ratings':{str(i['id']):i['self_score'] for i in items},'status':'Approved'});self.assertEqual(next(x for x in s.gaps(d,u) if x['skill']=='Java')['gap'],5);self.d.commit();self.assertEqual(len(s.rows(d,'SELECT * FROM progress WHERE assignment_id=?',(aid,))),3)
 def test_exports(self):
  data=s.gaps(self.d,self.admin)
  for kind,signature in [('csv',b'\xef\xbb\xbf'),('xlsx',b'PK'),('pdf',b'%PDF')]:
   body,_,ext=export_report(data,kind);self.assertTrue(body.startswith(signature));self.assertEqual(ext,kind)
if __name__=='__main__':unittest.main(verbosity=2)
