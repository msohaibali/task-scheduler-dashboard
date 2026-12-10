import unittest,tempfile,hashlib,json,os
from pathlib import Path
from fastapi.testclient import TestClient
from app import create_app,load_tasks,MAX_LOG_BYTES
class TestApp(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.calls=[]
        task={'id':'x','name':'Test','path':'\\','label':'Test','allow_stop':False,'allow_schedule_changes':False}
        self.logs=Path(self.tmp.name)/'logs';self.logs.mkdir();task['log_path']=str(self.logs)
        salt=b'x'*32; auth={'salt':salt.hex(),'hash':hashlib.pbkdf2_hmac('sha256',b'long-test-password',salt,600000).hex()}
        def backend(p):
            self.calls.append(p)
            return [{'id':'x','state':'Ready','enabled':True,'multiple_instances':'IgnoreNew'}] if p['operation']=='list' else {'accepted':True}
        self.c=TestClient(create_app({'x':task},auth,Path(self.tmp.name)/'audit.sqlite3',backend),base_url='http://127.0.0.1:8765');self.headers={'Origin':'http://127.0.0.1:8765'}
    def login(self):
        r=self.c.post('/api/login',json={'password':'long-test-password'},headers=self.headers);self.assertEqual(r.status_code,200);self.headers['X-CSRF-Token']=r.json()['csrf']
    def test_auth_and_csrf(self):
        self.assertEqual(self.c.get('/api/tasks').status_code,401);self.login();self.assertEqual(self.c.get('/api/tasks').status_code,200)
        self.assertEqual(self.c.post('/api/tasks/x/run',headers={'Origin':self.headers['Origin']}).status_code,403)
        self.assertEqual(self.c.post('/api/tasks/x/run',headers={**self.headers,'Origin':'https://untrusted.example'}).status_code,403)
        self.assertEqual(self.c.post('/api/logout',headers=self.headers).status_code,200);self.assertEqual(self.c.get('/api/tasks').status_code,401)
    def test_allowlist_and_run(self):
        self.login()
        for path,status in [('unknown/run',404),('x/stop',403),('x/disable',403),('x/enable',403),('x/other',404)]:self.assertEqual(self.c.post('/api/tasks/'+path,headers=self.headers).status_code,status)
        self.assertEqual(len(self.calls),0);self.assertEqual(self.c.post('/api/tasks/x/run',headers=self.headers).status_code,200);self.assertEqual(self.c.post('/api/tasks/x/run',headers=self.headers).status_code,409);self.assertEqual(len(self.calls),1)
        self.assertTrue(any('not completion' in e['result'] for e in self.c.get('/api/audit').json()['entries']))
    def test_local_host(self):
        self.assertIn(self.c.get('/',headers={'Host':'outside.example'}).status_code,(400,403));self.assertEqual(self.c.get('/').status_code,200)
    def test_config(self):
        self.assertEqual(len(load_tasks(Path(__file__).resolve().parent.parent/'config.example.json')),3)
        path=Path(self.tmp.name)/'config.json';path.write_text(json.dumps({'tasks':[{'id':'x','name':'*','label':'Bad','path':'\\'}]}))
        with self.assertRaises(ValueError):load_tasks(path)
    def test_logs_auth_and_listing(self):
        old=self.logs/'older.log';old.write_text('old');os.utime(old,(1000,1000))
        (self.logs/'recent.LOG').write_text('new')
        (self.logs/'secret.txt').write_text('not a log')
        (self.logs/'folder.log').mkdir()
        self.assertEqual(self.c.get('/api/tasks/x/logs').status_code,401)
        self.assertEqual(self.c.get('/api/tasks/x/logs/content',params={'name':'recent.LOG'}).status_code,401)
        self.login()
        r=self.c.get('/api/tasks/x/logs');self.assertEqual(r.status_code,200)
        self.assertEqual([f['name'] for f in r.json()['files']],['recent.LOG','older.log'])
        t=self.c.get('/api/tasks').json()['tasks'][0];self.assertTrue(t['has_logs']);self.assertNotIn('log_path',t)
        self.assertEqual(self.c.get('/api/tasks/unknown/logs').status_code,404)
    def test_log_content_and_restricted_paths(self):
        self.login();value='<script>alert(1)</script>\nArabic: مرحبا'
        (self.logs/'run 1.log').write_text(value,encoding='utf-8')
        outside=self.logs.parent/'outside.log';outside.write_text('secret')
        (self.logs/'hidden.txt').write_text('secret')
        (self.logs/'nested').mkdir();(self.logs/'nested'/'deep.log').write_text('secret')
        try: (self.logs/'link.log').symlink_to(outside)
        except OSError: pass
        r=self.c.get('/api/tasks/x/logs/content',params={'name':'run 1.log'});self.assertEqual(r.status_code,200);self.assertEqual(r.json()['content'],value)
        for name in ['../outside.log','..\\outside.log',str(outside),'hidden.txt','nested/deep.log','link.log','run 1.log:stream.log','missing.log']:
            self.assertEqual(self.c.get('/api/tasks/x/logs/content',params={'name':name}).status_code,404,name)
        self.assertTrue(any(e['action']=='view_log' for e in self.c.get('/api/audit').json()['entries']))
    def test_large_and_utf16_logs(self):
        self.login();(self.logs/'large.log').write_bytes(b'a'*MAX_LOG_BYTES+b'END')
        d=self.c.get('/api/tasks/x/logs/content',params={'name':'large.log'}).json();self.assertTrue(d['truncated']);self.assertEqual(len(d['content']),MAX_LOG_BYTES);self.assertTrue(d['content'].endswith('END'))
        (self.logs/'utf16.log').write_text('Log test مرحبا',encoding='utf-16')
        d=self.c.get('/api/tasks/x/logs/content',params={'name':'utf16.log'}).json();self.assertEqual(d['content'],'Log test مرحبا');self.assertFalse(d['truncated'])
    def test_missing_log_folder(self):
        self.login();self.logs.rmdir();self.assertEqual(self.c.get('/api/tasks/x/logs').status_code,503)
    def test_optional_log_path_and_legacy_migration(self):
        config=Path(self.tmp.name)/'config.json'
        base={'id':'x','name':'Example','label':'Example','path':'\\'}
        for value in ('',None):
            config.write_text(json.dumps({'tasks':[dict(base,log_path=value,log_dir=str(self.logs))]}))
            self.assertNotIn('log_path',load_tasks(config)['x'])
        config.write_text(json.dumps({'tasks':[base]}))
        self.assertNotIn('log_path',load_tasks(config)['x'])
        config.write_text(json.dumps({'tasks':[dict(base,log_dir=str(self.logs))]}))
        self.assertEqual(load_tasks(config)['x']['log_path'],str(self.logs))
        config.write_text(json.dumps({'tasks':[dict(base,log_path=str(self.logs))]}))
        self.assertEqual(load_tasks(config)['x']['log_path'],str(self.logs))
        for value in ('relative/logs',42):
            config.write_text(json.dumps({'tasks':[dict(base,log_path=value)]}))
            with self.assertRaises(ValueError): load_tasks(config)
    def test_disabled_logs(self):
        task={'id':'plain','name':'Plain','label':'Plain','path':'\\','allow_stop':False,'allow_schedule_changes':False}
        salt=b'x'*32
        auth={'salt':salt.hex(),'hash':hashlib.pbkdf2_hmac('sha256',b'long-test-password',salt,600000).hex()}
        self.c=TestClient(create_app({'plain':task},auth,Path(self.tmp.name)/'other.sqlite3',lambda p: [{'id':'plain','state':'Ready'}]),base_url='http://127.0.0.1:8765')
        self.login()
        self.assertFalse(self.c.get('/api/tasks').json()['tasks'][0]['has_logs'])
        self.assertEqual(self.c.get('/api/tasks/plain/logs').status_code,404)
        self.assertEqual(self.c.get('/api/tasks/plain/logs/content',params={'name':'test.log'}).status_code,404)
    def test_public_host_opt_in(self):
        tunnel={'Host':'demo.trycloudflare.com','Origin':'https://demo.trycloudflare.com'}
        self.assertEqual(self.c.post('/api/login',json={'password':'long-test-password'},headers=tunnel).status_code,403)
        salt=b'x'*32;auth={'salt':salt.hex(),'hash':hashlib.pbkdf2_hmac('sha256',b'long-test-password',salt,600000).hex()}
        app=create_app({},auth,Path(self.tmp.name)/'pub.sqlite3',lambda p:[],public_host='Demo.trycloudflare.com')
        c=TestClient(app,base_url='https://demo.trycloudflare.com')
        self.assertEqual(c.post('/api/login',json={'password':'long-test-password'},headers={'Origin':'https://demo.trycloudflare.com'}).status_code,200)
        self.assertEqual(c.post('/api/logout',headers={'Origin':'https://other.trycloudflare.com'}).status_code,403)
        for bad in ('*','https://demo.trycloudflare.com','demo','a.com:80'):
            with self.assertRaises(ValueError,msg=bad):create_app({},auth,Path(self.tmp.name)/'bad.sqlite3',lambda p:[],public_host=bad)
if __name__=='__main__':unittest.main()
