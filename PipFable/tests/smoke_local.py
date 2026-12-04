import os, subprocess, sys, time, json, urllib.request, urllib.error, tempfile
from pathlib import Path
root=Path.cwd(); tmp=tempfile.TemporaryDirectory(); env=dict(os.environ, PIPFABLE_DB_PATH=tmp.name+'/test.db', PIPFABLE_ADMIN='TestingOnly123!'); env.pop('DATABASE_URL',None); env.pop('VERCEL',None)
def start():
 p=subprocess.Popen([sys.executable,'-m','backend.server','--port','18792'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 for _ in range(50):
  try: req('/api/health'); return p
  except Exception: time.sleep(.1)
 p.terminate(); raise RuntimeError('startup')
def req(path,data=None,token=None,admin=None):
 headers={'Content-Type':'application/json'}
 if token: headers['X-Session-Token']=token
 if admin: headers['X-Admin-Token']=admin
 r=urllib.request.Request('http://127.0.0.1:18792'+path,data=json.dumps(data).encode() if data is not None else None,headers=headers)
 with urllib.request.urlopen(r,timeout=5) as f:
  body=f.read(); return json.loads(body) if 'json' in f.headers.get('Content-Type','') else body
p=start()
try:
 assert b'<html' in req('/').lower(); assert req('/api/health')['ok']; assert req('/api/lessons')['ok']; assert req('/api/leaderboard')['ok']
 u=req('/api/auth/signup',{'trader_name':'Test User','email':'test@example.com','password':'Testing123!'})
 t=u['token']; assert req('/api/auth/me',token=t)['ok']; a=req('/api/admin/login',{'password':'TestingOnly123!'})['token']; assert req('/api/admin/overview',admin=a)['ok']
 lesson=req('/api/lessons')['lessons'][0]['id']; assert req('/api/lesson/complete',{'lesson_id':lesson},token=t)['ok']
 p.terminate(); p.wait(); p=start(); assert req('/api/auth/me',token=t)['ok']; assert req('/api/admin/overview',admin=a)['ok']; assert req('/api/state',token=t)['ok']; assert req('/api/auth/logout',{},token=t)['ok']
 try: req('/api/auth/me',token=t); raise AssertionError('logout')
 except urllib.error.HTTPError as e: assert e.code==401
 assert req('/api/auth/login',{'username':'test@example.com','password':'Testing123!'})['ok']
 print('PASS: home, health, lessons, leaderboard, signup, auth, admin, lesson completion, restart persistence, state, logout and login')
finally:
 p.terminate(); p.wait()
