"""Explicit local demo upgrade; preserves IDs and related records."""
from server import DB, connect, hashpw
ACCOUNTS=[
 ('admin@skillbridge.example','faaiz@skillbridge.example','Faaiz','Faaiz@2026!','admin'),
 ('manager@skillbridge.example','mustafa.tariq@skillbridge.example','Mustafa Tariq','Mustafa@2026!','manager'),
 ('employee@skillbridge.example','sohaib.khan@skillbridge.example','Sohaib Khan','Sohaib@2026!','employee'),
]
def upgrade(d):
 changed=0
 for old,new,name,pw,role in ACCOUNTS:
  row=d.execute('SELECT id,role FROM users WHERE email=?',(old,)).fetchone()
  if not row:continue
  if row['role']!=role:raise ValueError(f'Unexpected role for {old}; no changes committed.')
  if d.execute('SELECT 1 FROM users WHERE email=?',(new,)).fetchone():raise ValueError(f'Email {new} already exists; no changes committed.')
  d.execute('UPDATE users SET name=?,email=?,password=? WHERE id=?',(name,new,hashpw(pw),row['id']))
  d.execute('DELETE FROM sessions WHERE user_id=?',(row['id'],))
  changed+=1
 return changed
if __name__=='__main__':
 if not DB.exists():raise SystemExit('No existing database. Start the website normally to create the updated demo.')
 with connect() as d:changed=upgrade(d)
 print(f'Updated {changed} demo account(s). Existing training and assessment records preserved.')
