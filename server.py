import os, sqlite3, json, secrets, hashlib, hmac, csv, io, re, datetime, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from http.cookies import SimpleCookie
ROOT=Path(__file__).parent; DB=Path(os.environ.get('SKILLBRIDGE_DB',ROOT/'skillbridge.db')); TODAY=lambda:datetime.date.today().isoformat()
class DatabaseConnection(sqlite3.Connection):
 def __exit__(self,*args):
  try:return super().__exit__(*args)
  finally:self.close()
def connect():
 d=sqlite3.connect(DB,factory=DatabaseConnection); d.row_factory=sqlite3.Row; d.execute('PRAGMA foreign_keys=ON'); return d
def hashpw(p,s=None):
 s=s or secrets.token_hex(16); return s+':'+hashlib.scrypt(p.encode(),salt=bytes.fromhex(s),n=16384,r=8,p=1).hex()
def checkpw(p,h): return hmac.compare_digest(hashpw(p,h.split(':')[0]),h)
def rows(d,q,args=()):return [dict(r) for r in d.execute(q,args)]
def one(d,q,args=()):return next(iter(rows(d,q,args)),None)
def gap(required,current):return None if current is None else max(0,required-current)
def priority(g):return 'Not assessed' if g is None else 'No gap' if g==0 else 'Low' if g<=10 else 'Medium' if g<=25 else 'High' if g<=40 else 'Critical'
def init():
 with connect() as d:
  d.executescript((ROOT/'schema.sql').read_text())
  if d.execute('SELECT COUNT(*) FROM users').fetchone()[0]:return
  from seed import seed
  seed(d)
def notify(d,u,msg):d.execute('INSERT INTO notifications(user_id,message) VALUES(?,?)',(u,msg))
def audit(d,u,msg):d.execute('INSERT INTO audit(user_id,message) VALUES(?,?)',(u,msg))
def scope(u):return ('1=1',[]) if u['role']=='admin' else ('(u.id=? OR u.manager_id=?)',[u['id'],u['id']]) if u['role']=='manager' else ('u.id=?',[u['id']])
def allowed(d,u,i):
 s,a=scope(u);return one(d,'SELECT u.id FROM users u WHERE '+s+' AND u.id=?',a+[i]) is not None

def gaps(d,u):
 s,a=scope(u)
 data=rows(d,'''SELECT u.id employee_id,u.name employee,dep.name department,s.id skill_id,s.name skill,s.category,r.required,(SELECT ai.verified FROM assessment_items ai JOIN skill_assessments sa ON sa.id=ai.assessment_id WHERE sa.employee_id=u.id AND ai.skill_id=s.id AND sa.status='Approved' ORDER BY sa.id DESC LIMIT 1) current FROM users u JOIN role_skills r ON r.role_id=u.job_id JOIN skills s ON s.id=r.skill_id LEFT JOIN departments dep ON dep.id=u.department_id WHERE u.role='employee' AND u.active=1 AND '''+s,a)
 for x in data:
  x['gap']=gap(x['required'],x['current']);x['priority']=priority(x['gap']);x['match']=None if x['current'] is None or not x['required'] else round(min(100,x['current']/x['required']*100),2)
 return data

def state(d,u):
 s,a=scope(u); g=gaps(d,u); ids=[x['id'] for x in rows(d,'SELECT u.id FROM users u WHERE '+s,a)];marks=','.join('?' for _ in ids)
 out={'me':{k:v for k,v in u.items() if k not in ('password','session_token')},'departments':rows(d,'SELECT * FROM departments'),'roles':rows(d,'SELECT j.*,d.name department FROM job_roles j LEFT JOIN departments d ON d.id=j.department_id'),'skills':rows(d,'SELECT * FROM skills'),'requirements':rows(d,'SELECT r.*,j.name role,s.name skill FROM role_skills r JOIN job_roles j ON j.id=r.role_id JOIN skills s ON s.id=r.skill_id'),'users':rows(d,'SELECT u.id,u.name,u.email,u.role,u.active,u.manager_id,u.department_id,u.job_id,dep.name department,j.name job FROM users u LEFT JOIN departments dep ON dep.id=u.department_id LEFT JOIN job_roles j ON j.id=u.job_id WHERE '+s,a),'gaps':g,'courses':rows(d,'SELECT t.*,s.name skill FROM courses t JOIN skills s ON s.id=t.skill_id'),'modules':rows(d,'SELECT * FROM modules'),'assessments':rows(d,f'SELECT a.*,u.name employee FROM skill_assessments a JOIN users u ON u.id=a.employee_id WHERE employee_id IN ({marks}) ORDER BY a.id DESC',ids),'items':rows(d,f'SELECT i.*,s.name skill FROM assessment_items i JOIN skill_assessments a ON a.id=i.assessment_id JOIN skills s ON s.id=i.skill_id WHERE a.employee_id IN ({marks})',ids),'requests':rows(d,f'SELECT r.*,u.name employee,c.title course FROM requests r JOIN users u ON u.id=r.employee_id JOIN courses c ON c.id=r.course_id WHERE employee_id IN ({marks}) ORDER BY r.id DESC',ids),'assignments':rows(d,f'SELECT a.*,u.name employee,c.title course,c.passing FROM assignments a JOIN users u ON u.id=a.employee_id JOIN courses c ON c.id=a.course_id WHERE employee_id IN ({marks}) ORDER BY a.id DESC',ids),'notifications':rows(d,'SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC',(u['id'],)),'questions':rows(d,'SELECT * FROM questions') if u['role']=='admin' else [],'audit':rows(d,'SELECT a.*,u.name FROM audit a JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 100') if u['role']=='admin' else []}
 for x in out['assignments']:
  x['done']=[r['module_id'] for r in rows(d,'SELECT module_id FROM progress WHERE assignment_id=?',(x['id'],))]; total=sum(m['course_id']==x['course_id'] for m in out['modules']);x['progress']=round(len(x['done'])*100/total) if total else 0
  x['evaluations']=rows(d,'SELECT * FROM evaluations WHERE assignment_id=?',(x['id'],));x['attempts']=rows(d,'SELECT id,kind,score,created FROM attempts WHERE assignment_id=?',(x['id'],))
  if x['status'] not in ('Completed','Cancelled') and x['due']<TODAY():x['status']='Overdue'
 out['recommendations']=sorted([{'employee_id':x['employee_id'],'employee':x['employee'],'course_id':c['id'],'title':c['title'],'reason':f"{x['skill']}: {x['gap']} point gap ({x['priority']})",'gap':x['gap']} for x in g if x['gap'] and x['current'] is not None for c in out['courses'] if c['skill_id']==x['skill_id'] and c['active'] and not any(a['course_id']==c['id'] and a['employee_id']==x['employee_id'] and a['status'] not in ('Completed','Cancelled') for a in out['assignments'])],key=lambda x:-x['gap'])
 return out
class Problem(Exception):pass
def require(ok,msg='Not permitted'):
 if not ok:raise Problem(msg)
def score(v,lo=0,hi=100):
 v=int(v);require(lo<=v<=hi,'Invalid rating');return v

def action(d,u,p):
 a=p.get('action');role=u['role'];uid=u['id'];admin=role=='admin';supervisor=role in ('admin','manager')
 if a=='save':
  require(admin);table=p['table']; fields={'departments':['name','description','active'],'job_roles':['name','department_id','description','active'],'skills':['name','category','description','active'],'courses':['title','skill_id','description','difficulty','duration','method','passing','active'],'modules':['course_id','title','content'],'users':['name','email','role','department_id','job_id','manager_id','active'],'role_skills':['role_id','skill_id','required'],'questions':['course_id','prompt','options','correct']}[table]; values=[p.get(f) for f in fields];require(all(v is not None for v in values),'Missing fields');
  for i,f in enumerate(fields):
   if f in ('department_id','job_id','manager_id') and values[i]=='':values[i]=None
   if f in ('name','title','email'):require(str(values[i]).strip(),'Name/email required')
   if f in ('required','passing'):values[i]=score(values[i])
  if table=='questions':
   options=json.loads(values[2]);require(isinstance(options,list) and len(options)>=2 and all(isinstance(o,str) and o.strip() for o in options),'Enter at least two options');values[3]=score(values[3],0,len(options)-1);require(str(values[1]).strip(),'Question required')
  if table=='users':
   require(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',str(values[1])),'Invalid email');require(values[2] in ('employee','manager','admin'),'Invalid role')
   if p.get('id')==uid:require(values[2]=='admin' and int(values[-1])==1,'Cannot deactivate or demote yourself')
   if not p.get('id'):
    require(len(p.get('password',''))>=10,'Password requires at least 10 characters');fields+=['password'];values+=[hashpw(p['password'])]
  if p.get('id'):d.execute(f'UPDATE {table} SET '+','.join(f+'=?' for f in fields)+' WHERE id=?',values+[p['id']])
  else:d.execute(f'INSERT INTO {table}('+','.join(fields)+') VALUES('+','.join('?' for _ in fields)+')',values)
 elif a=='assessment':
  require(role=='employee'); req=rows(d,'SELECT skill_id FROM role_skills WHERE role_id=?',(u['job_id'],)); ratings=p['ratings'];require(req and all(str(x['skill_id']) in ratings for x in req),'Complete all ratings'); aid=p.get('id');
  if aid:
   require(one(d,"SELECT id FROM skill_assessments WHERE id=? AND employee_id=? AND status='Draft'",(aid,uid)),'Draft not found');d.execute('UPDATE skill_assessments SET status=?,comment=? WHERE id=?',('Submitted' if p.get('submit') else 'Draft',p.get('comment',''),aid));d.execute('DELETE FROM assessment_items WHERE assessment_id=?',(aid,))
  else:aid=d.execute('INSERT INTO skill_assessments(employee_id,status,comment) VALUES(?,?,?)',(uid,'Submitted' if p.get('submit') else 'Draft',p.get('comment',''))).lastrowid
  for x in req:d.execute('INSERT INTO assessment_items(assessment_id,skill_id,self_score) VALUES(?,?,?)',(aid,x['skill_id'],score(ratings[str(x['skill_id'])])))
  if p.get('submit') and u['manager_id']:notify(d,u['manager_id'],u['name']+' submitted a skill assessment.')
 elif a=='review':
  require(supervisor);sa=one(d,'SELECT * FROM skill_assessments WHERE id=?',(p['id'],));require(sa and allowed(d,u,sa['employee_id']) and sa['status']=='Submitted');require(p['status'] in ('Approved','Revision Required'))
  for it in rows(d,'SELECT * FROM assessment_items WHERE assessment_id=?',(p['id'],)):
   v=score(p['ratings'][str(it['id'])]);require(v==it['self_score'] or p.get('comment','').strip(),'Explain adjusted scores');d.execute('UPDATE assessment_items SET verified=? WHERE id=?',(v,it['id']))
  d.execute('UPDATE skill_assessments SET status=?,review_comment=? WHERE id=?',(p['status'],p.get('comment',''),p['id']));notify(d,sa['employee_id'],'Skill assessment: '+p['status'])
 elif a=='request':
  require(role=='employee');c=one(d,'SELECT * FROM courses WHERE id=? AND active=1',(p['course_id'],));require(c,'Course unavailable');require(not one(d,"SELECT id FROM requests WHERE employee_id=? AND course_id=? AND status='Pending'",(uid,c['id'])),'Request already pending');require(not one(d,"SELECT id FROM assignments WHERE employee_id=? AND course_id=? AND status NOT IN ('Completed','Cancelled')",(uid,c['id'])),'Already assigned');d.execute('INSERT INTO requests(employee_id,course_id,status) VALUES(?,?,?)',(uid,c['id'],'Pending')); 
  if u['manager_id']:notify(d,u['manager_id'],u['name']+' requested '+c['title'])
 elif a in ('approve','assign'):
  require(supervisor)
  if a=='approve':
   r=one(d,'SELECT * FROM requests WHERE id=?',(p['id'],));require(r and r['status']=='Pending' and allowed(d,u,r['employee_id']));eid,cid=r['employee_id'],r['course_id']; status=p['status'];require(status in ('Approved','Rejected'));d.execute('UPDATE requests SET status=? WHERE id=?',(status,r['id']));notify(d,eid,'Training request '+status.lower());
   if status=='Rejected':audit(d,uid,a);return
  else:eid,cid=int(p['employee_id']),int(p['course_id']);require(allowed(d,u,eid))
  require(one(d,"SELECT id FROM users WHERE id=? AND role='employee' AND active=1",(eid,)) and one(d,'SELECT id FROM courses WHERE id=? AND active=1',(cid,)));require(not one(d,"SELECT id FROM assignments WHERE employee_id=? AND course_id=? AND status NOT IN ('Completed','Cancelled')",(eid,cid)),'Already assigned');due=p.get('due') or (datetime.date.today()+datetime.timedelta(days=30)).isoformat();require(datetime.date.fromisoformat(due)>=datetime.date.today(),'Due date must be in the future');d.execute('INSERT INTO assignments(employee_id,course_id,assigned_by,due,status) VALUES(?,?,?,?,?)',(eid,cid,uid,due,'Assigned'));notify(d,eid,'New training assignment')
 elif a in ('module','quiz','evaluation'):
  x=one(d,'SELECT a.*,c.passing FROM assignments a JOIN courses c ON c.id=a.course_id WHERE a.id=?',(p['id'],));require(x and allowed(d,u,x['employee_id']));owner=uid==x['employee_id'] and role=='employee';aid=x['id'];cid=x['course_id']
  if a=='module':
   require(owner and x['status']!='Completed');require(one(d,"SELECT id FROM attempts WHERE assignment_id=? AND kind='pre'",(aid,)),'Complete pre-assessment first');require(one(d,'SELECT id FROM modules WHERE id=? AND course_id=?',(p['module_id'],cid)));d.execute('INSERT OR IGNORE INTO progress VALUES(?,?)',(aid,p['module_id']));d.execute("UPDATE assignments SET status='In Progress' WHERE id=?",(aid,))
  elif a=='quiz':
   require(owner and x['status']!='Completed');kind=p['kind'];require(kind in ('pre','post'));require(not one(d,"SELECT id FROM attempts WHERE assignment_id=? AND kind='pre'",(aid,)) if kind=='pre' else one(d,"SELECT id FROM attempts WHERE assignment_id=? AND kind='pre'",(aid,)),'Invalid assessment order');qs=rows(d,'SELECT * FROM questions WHERE course_id=?',(cid,));require(qs and all(str(q['id']) in p['answers'] for q in qs),'Answer every question');
   if kind=='post':require(d.execute('SELECT COUNT(*) FROM progress WHERE assignment_id=?',(aid,)).fetchone()[0]==d.execute('SELECT COUNT(*) FROM modules WHERE course_id=?',(cid,)).fetchone()[0],'Complete all modules first')
   result=round(100*sum(str(q['correct'])==str(p['answers'][str(q['id'])]) for q in qs)/len(qs),2);d.execute('INSERT INTO attempts(assignment_id,kind,score) VALUES(?,?,?)',(aid,kind,result));
   if kind=='post' and result>=x['passing']:d.execute("UPDATE assignments SET status='Completed',completed=date('now') WHERE id=?",(aid,));notify(d,uid,'Training completed successfully')
  else:
   level=int(p['level']);require(x['status']=='Completed','Complete training first');require((level==1 and owner) or (level in (3,4) and supervisor));
   if level in (3,4):require(x['completed'] and (datetime.date.today()-datetime.date.fromisoformat(x['completed'])).days>=7,'Observation period: 7 days after completion')
   if level in (1,3):vals=[score(v,1,5) for v in p['ratings']];require(len(vals)==5,'Five ratings required');val=sum(vals)/len(vals);detail=json.dumps(vals)
   else:
    b=float(p['baseline']);f=float(p['followup']);require(p['direction'] in ('increase','decrease') and p['kpi'].strip() and p['unit'].strip(),'Invalid KPI');val=(f-b) if p['direction']=='increase' else (b-f);detail=json.dumps({k:p[k] for k in ('kpi','unit','baseline','followup','direction')})
   require(not one(d,'SELECT id FROM evaluations WHERE assignment_id=? AND level=?',(aid,level)),'Evaluation already recorded');d.execute('INSERT INTO evaluations(assignment_id,level,value,detail,comment) VALUES(?,?,?,?,?)',(aid,level,val,detail,p.get('comment','')))
 elif a=='read':d.execute('UPDATE notifications SET read=1 WHERE user_id=?',(uid,))
 elif a=='profile':require(p['name'].strip());d.execute('UPDATE users SET name=? WHERE id=?',(p['name'],uid))
 elif a=='password':require(checkpw(p['old'],u['password']),'Incorrect current password');require(len(p['new'])>=10,'Minimum 10 characters');d.execute('UPDATE users SET password=? WHERE id=?',(hashpw(p['new']),uid));d.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
 else:raise Problem('Unknown action')
 audit(d,uid,a)
class Handler(BaseHTTPRequestHandler):
 def respond(self,status,body,typ='application/json',headers={}):
  if not isinstance(body,bytes):body=json.dumps(body).encode() if typ=='application/json' else body.encode()
  self.send_response(status);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(body)));self.send_header('X-Content-Type-Options','nosniff');self.send_header('Cache-Control','no-store');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','same-origin');
  for k,v in headers.items():self.send_header(k,v)
  self.end_headers();self.wfile.write(body)
 def user(self,d):
  c=SimpleCookie(self.headers.get('Cookie',''));t=c.get('sb');return one(d,'SELECT u.*,s.token session_token FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>? AND u.active=1',(t.value,time.time())) if t else None
 def do_GET(self):
  path=urlparse(self.path).path
  if path in ('/','/app','/login'):return self.respond(200,(ROOT/'static/index.html').read_bytes(),'text/html; charset=utf-8')
  if path in ('/style.css','/app.js','/logo.svg'):return self.respond(200,(ROOT/'static'/path[1:]).read_bytes(),{'/style.css':'text/css','/app.js':'application/javascript','/logo.svg':'image/svg+xml'}[path])
  with connect() as d:
   u=self.user(d)
   if not u:return self.respond(401,{'error':'Please sign in'})
   if path=='/api/state':
    st=state(d,u);st['me'].pop('session_token',None);return self.respond(200,st)
   if path=='/api/questions':
    aid=parse_qs(urlparse(self.path).query).get('id',[''])[0];x=one(d,'SELECT * FROM assignments WHERE id=?',(aid,));
    if not x or x['employee_id']!=u['id']:return self.respond(403,{'error':'Not permitted'})
    return self.respond(200,rows(d,'SELECT id,prompt,options FROM questions WHERE course_id=?',(x['course_id'],)))
   if path=='/api/export':
    args=parse_qs(urlparse(self.path).query);kind=args.get('format',['csv'])[0];search=args.get('q',[''])[0].lower();filt=args.get('filter',[''])[0];data=[x for x in gaps(d,u) if (not search or any(search in str(v).lower() for v in x.values())) and (not filt or filt in x.values())];
    from exports import export_report
    body,typ,ext=export_report(data,kind)
    return self.respond(200,body,typ,{'Content-Disposition':'attachment; filename=skillbridge-report.'+ext})
  self.respond(404,{'error':'Not found'})
 def do_POST(self):
  try:
   require(self.headers.get('Content-Type','').startswith('application/json'),'JSON required');require(self.headers.get('Origin') in (None,'http://'+self.headers.get('Host'),'https://'+self.headers.get('Host')),'Invalid origin');n=int(self.headers.get('Content-Length','0'));require(n<1000000,'Request too large');p=json.loads(self.rfile.read(n));path=urlparse(self.path).path
   with connect() as d:
    if path=='/api/login':
     u=one(d,'SELECT * FROM users WHERE email=? AND active=1',(p.get('email','').lower(),));require(u and checkpw(p.get('password',''),u['password']),'Invalid email or password');t=secrets.token_urlsafe(32);d.execute('INSERT INTO sessions VALUES(?,?,?)',(t,u['id'],time.time()+86400));d.commit();return self.respond(200,{'ok':True},headers={'Set-Cookie':f'sb={t}; HttpOnly; SameSite=Strict; Path=/; Max-Age=86400'+('; Secure' if os.environ.get('HTTPS') else '')})
    if path=='/api/contact':require(p.get('name','').strip() and '@' in p.get('email','') and p.get('message','').strip(),'Complete all fields');d.execute('INSERT INTO contacts(name,email,message) VALUES(?,?,?)',(p['name'],p['email'],p['message']));return self.respond(200,{'ok':True})
    u=self.user(d)
    if not u:return self.respond(401,{'error':'Please sign in'})
    if path=='/api/logout':d.execute('DELETE FROM sessions WHERE token=?',(u['session_token'],));return self.respond(200,{'ok':True},headers={'Set-Cookie':'sb=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict'})
    require(path=='/api/action');action(d,u,p);d.commit();return self.respond(200,{'ok':True})
  except (Problem,ValueError,KeyError,TypeError,sqlite3.IntegrityError) as e:self.respond(400,{'error':str(e) if isinstance(e,Problem) else 'Invalid or duplicate data. Check your entries.'})
  except Exception as e:print(repr(e));self.respond(500,{'error':'An unexpected error occurred'})
if __name__=='__main__':
 init();port=int(os.environ.get('PORT',8000));print(f'SkillBridge: http://localhost:{port}',flush=True);ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()
