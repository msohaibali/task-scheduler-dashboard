import unittest,tempfile,hashlib,json,os
from pathlib import Path
from fastapi.testclient import TestClient
from app import create_app,load_tasks,MAX_LOG_BYTES,normalize_tasks,save_tasks,make_id,ConflictError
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
        (self.logs/'run 1.log').write_bytes(value.encode('utf-8'))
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
    def test_config_core(self):
        self.assertEqual(normalize_tasks([]),{})
        mk=lambda i:{'id':f't{i}','label':f'T{i}','path':'\\','name':f'N{i}'}
        with self.assertRaises(ConflictError):normalize_tasks([mk(i) for i in range(51)])
        with self.assertRaises(ConflictError):normalize_tasks([mk(1),dict(mk(2),name='n1')])
        try: normalize_tasks([dict(mk(1),name='a*')]); self.fail('wildcard accepted')
        except ConflictError: self.fail('wildcard raised ConflictError')
        except ValueError: pass
        path=Path(self.tmp.name)/'config.json'
        data=normalize_tasks([dict(mk(1),log_path=str(self.logs)),dict(mk(2),log_dir=str(self.logs),log_path='')])
        save_tasks(path,data)
        self.assertEqual(load_tasks(path),data)
        raw=path.read_text(encoding='utf-8');self.assertNotIn('log_dir',raw);self.assertEqual(len(json.loads(raw)['tasks']),2)
        self.assertFalse(Path(str(path)+'.tmp').exists())
    def test_make_id(self):
        self.assertEqual(make_id('Daily Report',set()),'daily-report')
        self.assertEqual(make_id('Daily Report',{'daily-report'}),'daily-report-2')
        self.assertEqual(make_id('مرحبا',set()),'task')
        self.assertEqual(make_id('!!!',{'task'}),'task-2')
        self.assertLessEqual(len(make_id('x'*100,set())),48)
    def make_managed(self,backend=None,allow_create=False):
        self.cfg=Path(self.tmp.name)/'config.json'
        self.cfg.write_text(json.dumps({'tasks':[{'id':'x','name':'Test','path':'\\','label':'Test','log_path':str(self.logs)}]}),encoding='utf-8')
        self.mcalls=[]
        def fake(p):
            self.mcalls.append(p)
            if p['operation']=='list': return [{'id':t['id'],'state':'Unavailable' if t['name']=='Missing' else 'Ready'} for t in p['tasks']]
            if p['operation']=='discover': return [{'path':'\\Microsoft\\','name':'X','state':'Ready'},{'path':'\\Automation\\','name':'InvoiceExport','state':'Ready'},{'path':'\\','name':'DailyReport','state':'Disabled'}]
            return {'accepted':True}
        salt=b'x'*32;auth={'salt':salt.hex(),'hash':hashlib.pbkdf2_hmac('sha256',b'long-test-password',salt,600000).hex()}
        c=TestClient(create_app(load_tasks(self.cfg),auth,Path(self.tmp.name)/'m.sqlite3',backend or fake,config_path=self.cfg,allow_create=allow_create),base_url='http://127.0.0.1:8765')
        r=c.post('/api/login',json={'password':'long-test-password'},headers={'Origin':'http://127.0.0.1:8765'});self.assertEqual(r.status_code,200)
        self.mh={'Origin':'http://127.0.0.1:8765','X-CSRF-Token':r.json()['csrf']}
        return c
    def change(self,c,method,url,task=None,password='long-test-password'):
        body={'password':password} if password is not None else {}
        if task is not None: body['task']=task
        return c.request(method,url,json=body,headers=self.mh)
    def disk(self): return json.loads(self.cfg.read_text(encoding='utf-8'))['tasks']
    def test_manage_add_edit_delete(self):
        c=self.make_managed();new={'label':'Invoice Export','path':'\\Automation\\','name':'InvoiceExport'}
        r=self.change(c,'POST','/api/config/tasks',new);self.assertEqual(r.status_code,201,r.text);self.assertEqual(r.json()['id'],'invoice-export')
        self.assertEqual(len(self.disk()),2)
        self.assertIn('invoice-export',[t['id'] for t in c.get('/api/tasks').json()['tasks']])
        self.assertEqual(c.get('/api/config/tasks').json()['tasks'][0]['log_path'],str(self.logs))
        r=self.change(c,'PUT','/api/config/tasks/invoice-export',dict(new,label='Invoices'));self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['id'],'invoice-export');self.assertEqual(self.disk()[1]['label'],'Invoices')
        before=len(self.mcalls)
        r=self.change(c,'DELETE','/api/config/tasks/invoice-export');self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json(),{'deleted':'invoice-export'})
        self.assertEqual(self.mcalls[before:],[]);self.assertEqual(len(self.disk()),1)
        self.assertEqual(c.get('/api/tasks/invoice-export/logs').status_code,404)
        self.assertEqual(self.change(c,'DELETE','/api/config/tasks/invoice-export').status_code,404)
        actions={e['action'] for e in c.get('/api/audit').json()['entries']}
        self.assertTrue({'config-add','config-edit','config-delete'}<=actions)
    def test_manage_password_and_rate_limit(self):
        c=self.make_managed();new={'label':'A','path':'\\Automation\\','name':'InvoiceExport'};orig=self.cfg.read_text()
        self.assertEqual(self.change(c,'POST','/api/config/tasks',new,password='wrong-password').status_code,403)
        self.assertEqual(self.cfg.read_text(),orig)
        self.assertEqual(self.change(c,'POST','/api/config/tasks',new,password=None).status_code,422)
        for _ in range(4): self.assertEqual(self.change(c,'PUT','/api/config/tasks/x',new,password='wrong-password').status_code,403)
        self.assertEqual(self.change(c,'POST','/api/config/tasks',new).status_code,429)
        self.assertEqual(self.cfg.read_text(),orig)
    def test_manage_validation(self):
        c=self.make_managed();ok={'label':'A','path':'\\Automation\\','name':'InvoiceExport'}
        for task,status in [(dict(ok,name='Inv*'),422),({'label':'Dup','path':'\\','name':'test'},409),(dict(ok,log_path='relative\\logs'),422),(dict(ok,log_path=str(Path(self.tmp.name)/'nope')),422),(dict(ok,name='Missing'),422)]:
            r=self.change(c,'POST','/api/config/tasks',task);self.assertEqual(r.status_code,status,(task,r.text))
        self.assertIn('not found',self.change(c,'POST','/api/config/tasks',dict(ok,name='Missing')).json()['detail'])
        self.assertEqual(self.change(c,'PUT','/api/config/tasks/x',{'label':'Renamed','path':'\\','name':'Test'}).status_code,200)
        self.assertEqual(self.change(c,'PUT','/api/config/tasks/nope',ok).status_code,404)
        self.cfg.write_text(json.dumps({'tasks':[{'id':f't{i}','label':'T','path':'\\','name':f'N{i}'} for i in range(50)]}))
        self.assertEqual(self.change(c,'POST','/api/config/tasks',ok).status_code,409)
    def test_manage_preserves_hand_edits_and_bad_file(self):
        c=self.make_managed();tasks=self.disk();tasks.append({'id':'hand','label':'Hand','path':'\\','name':'HandMade'})
        self.cfg.write_text(json.dumps({'tasks':tasks}))
        self.assertEqual(self.change(c,'POST','/api/config/tasks',{'label':'A','path':'\\Automation\\','name':'InvoiceExport'}).status_code,201)
        self.assertEqual([t['id'] for t in self.disk()],['x','hand','a'])
        self.cfg.write_text('{bad')
        r=self.change(c,'POST','/api/config/tasks',{'label':'B','path':'\\','name':'Other'});self.assertEqual(r.status_code,422);self.assertIn('config.json',r.json()['detail'])
        self.assertEqual(self.cfg.read_text(),'{bad')
    def test_discover(self):
        c=self.make_managed();rows=c.get('/api/windows-tasks').json()['tasks']
        self.assertEqual([r['path']+r['name'] for r in rows],['\\DailyReport','\\Automation\\InvoiceExport','\\Microsoft\\X'])
        self.assertTrue(any(e['action']=='discover' for e in c.get('/api/audit').json()['entries']))
        def broken(p):
            if p['operation']=='discover': raise RuntimeError('Windows Task Scheduler is only available on Windows.')
            return []
        c2=self.make_managed(broken);r=c2.get('/api/windows-tasks');self.assertEqual(r.status_code,503);self.assertIn('Windows',r.json()['detail'])
    def test_manage_requires_csrf_and_origin(self):
        c=self.make_managed();body={'password':'long-test-password','task':{'label':'A','path':'\\Automation\\','name':'InvoiceExport'}}
        self.assertEqual(c.post('/api/config/tasks',json=body,headers={'Origin':'http://127.0.0.1:8765'}).status_code,403)
        self.assertEqual(c.post('/api/config/tasks',json=body,headers={**self.mh,'Origin':'https://evil.example'}).status_code,403)
        self.assertEqual(len(self.disk()),1)
    def test_manage_disabled_without_config_path(self):
        self.login();self.assertIn(self.c.post('/api/config/tasks',json={},headers=self.headers).status_code,(404,405))
    def test_create_windows_task(self):
        c=self.make_managed(allow_create=True)
        self.assertTrue(c.get('/api/config/tasks').json()['can_create'])
        new={'label':'Nightly Backup','name':'NightlyBackup','program':'C:\\Scripts\\backup.bat','arguments':'--full "D:\\Data"','working_dir':'C:\\Scripts','trigger':'weekly','start':'2027-01-04T02:30','days':['Monday','Friday'],'repeat_minutes':60,'allow_stop':True}
        r=c.post('/api/windows-tasks',json={'password':'long-test-password','task':new},headers=self.mh);self.assertEqual(r.status_code,201,r.text)
        self.assertEqual(r.json()['id'],'nightly-backup');self.assertEqual(r.json()['path'],'\\TaskDashboard\\')
        sent=next(x for x in self.mcalls if x['operation']=='create')
        self.assertEqual(sent['task']['name'],'NightlyBackup');self.assertEqual(sent['spec']['days'],['Monday','Friday']);self.assertEqual(sent['spec']['arguments'],'--full "D:\\Data"')
        self.assertEqual(self.disk()[1]['path'],'\\TaskDashboard\\');self.assertTrue(self.disk()[1]['allow_stop'])
        self.assertTrue(any(e['action']=='task-create' and e['result']=='saved' for e in c.get('/api/audit').json()['entries']))
        r=c.post('/api/windows-tasks',json={'password':'long-test-password','task':dict(new,label='',trigger='startup',name='OnBoot',start=None,days=[],repeat_minutes=None)},headers=self.mh)
        self.assertEqual(r.status_code,201,r.text);self.assertEqual(r.json()['label'],'OnBoot')
        self.assertEqual(self.mcalls[-2]['spec'],{'program':'C:\\Scripts\\backup.bat','arguments':'--full "D:\\Data"','working_dir':'C:\\Scripts','trigger':'startup','start':None,'days':[],'repeat_minutes':None})
    def test_create_windows_task_validation(self):
        c=self.make_managed(allow_create=True);ok={'label':'J','name':'Job','program':'C:\\job.exe','trigger':'daily','start':'2027-01-04T09:00'}
        for bad in [dict(ok,name='a\\b'),dict(ok,name=' Job'),dict(ok,name='Jo*'),dict(ok,program='job.exe'),dict(ok,program='\\\\server\\share\\x.exe'),dict(ok,program='C:\\x.exe:ads'),dict(ok,working_dir='relative'),
                    dict(ok,arguments='a\nb'),dict(ok,start=None),dict(ok,start='tomorrow'),dict(ok,trigger='weekly'),dict(ok,trigger='logon',repeat_minutes=5)]:
            r=c.post('/api/windows-tasks',json={'password':'long-test-password','task':bad},headers=self.mh);self.assertEqual(r.status_code,422,(bad,r.text));self.assertIsInstance(r.json()['detail'],str)
        for bad in [dict(ok,trigger='hourly'),dict(ok,repeat_minutes=0),dict(ok,days=['Funday'])]:
            self.assertEqual(c.post('/api/windows-tasks',json={'password':'long-test-password','task':bad},headers=self.mh).status_code,422,bad)
        self.assertEqual(c.post('/api/windows-tasks',json={'password':'wrong-password','task':ok},headers=self.mh).status_code,403)
        self.assertEqual(c.post('/api/windows-tasks',json={'password':'long-test-password','task':ok},headers={'Origin':'http://127.0.0.1:8765'}).status_code,403)
        self.assertFalse(any(x['operation']=='create' for x in self.mcalls));self.assertEqual(len(self.disk()),1)
    def test_create_windows_task_off_by_default(self):
        c=self.make_managed();self.assertFalse(c.get('/api/config/tasks').json()['can_create'])
        r=c.post('/api/windows-tasks',json={'password':'long-test-password','task':{'label':'J','name':'Job','program':'C:\\job.exe','trigger':'logon'}},headers=self.mh)
        self.assertEqual(r.status_code,403);self.assertIn('TASK_DASHBOARD_ALLOW_CREATE',r.json()['detail'])
        self.assertFalse(any(x['operation']=='create' for x in self.mcalls));self.assertEqual(len(self.disk()),1)
    def test_create_windows_task_rejected_by_windows(self):
        def refuse(p):
            if p['operation']=='create': raise RuntimeError('A task with this name already exists in Windows Task Scheduler.')
            return [{'id':t['id'],'state':'Ready'} for t in p.get('tasks',[])]
        c=self.make_managed(refuse,allow_create=True)
        r=c.post('/api/windows-tasks',json={'password':'long-test-password','task':{'label':'J','name':'Job','program':'C:\\job.exe','trigger':'logon'}},headers=self.mh)
        self.assertEqual(r.status_code,409);self.assertIn('already exists',r.json()['detail']);self.assertEqual(len(self.disk()),1)
        self.assertTrue(any(e['result'].startswith('not created') for e in c.get('/api/audit').json()['entries']))
    def test_first_run_setup(self):
        auth_path=Path(self.tmp.name)/'auth.json'
        c=TestClient(create_app({},{},Path(self.tmp.name)/'s.sqlite3',lambda p:[],auth_path=auth_path),base_url='http://127.0.0.1:8765')
        h={'Origin':'http://127.0.0.1:8765'};pw='first-run-password'
        self.assertTrue(c.get('/api/setup').json()['needed'])
        self.assertEqual(c.post('/api/login',json={'password':pw},headers=h).status_code,409)
        for body,msg in [({'password':'short','confirm':'short'},'14'),({'password':pw,'confirm':pw+'x'},'match')]:
            r=c.post('/api/setup',json=body,headers=h);self.assertEqual(r.status_code,422);self.assertIn(msg,r.json()['detail'])
        self.assertFalse(auth_path.exists())
        r=c.post('/api/setup',json={'password':pw,'confirm':pw},headers=h);self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(c.get('/api/tasks').status_code,200)  # setup signs you in
        saved=json.loads(auth_path.read_text());self.assertNotIn(pw,auth_path.read_text())
        self.assertEqual(saved['hash'],hashlib.pbkdf2_hmac('sha256',pw.encode(),bytes.fromhex(saved['salt']),600000).hex())
        self.assertFalse(c.get('/api/setup').json()['needed'])
        self.assertEqual(c.post('/api/setup',json={'password':'another-long-password','confirm':'another-long-password'},headers=h).status_code,409)
        self.assertEqual(json.loads(auth_path.read_text()),saved)
        c.post('/api/logout',headers={**h,'X-CSRF-Token':r.json()['csrf']})
        self.assertEqual(c.post('/api/login',json={'password':pw},headers=h).status_code,200)
        self.assertIn('setup',[e['action'] for e in c.get('/api/audit').json()['entries']])
    def test_setup_refused_over_tunnel_and_never_overwrites(self):
        auth_path=Path(self.tmp.name)/'auth.json'
        app=create_app({},{},Path(self.tmp.name)/'t.sqlite3',lambda p:[],public_host='demo.trycloudflare.com',auth_path=auth_path)
        body={'password':'first-run-password','confirm':'first-run-password'}
        r=TestClient(app,base_url='https://demo.trycloudflare.com').post('/api/setup',json=body,headers={'Origin':'https://demo.trycloudflare.com'})
        self.assertEqual(r.status_code,403);self.assertFalse(auth_path.exists())
        auth_path.write_text('{"existing":true}')  # e.g. configure.py ran while the app was up
        r=TestClient(app,base_url='http://127.0.0.1:8765').post('/api/setup',json=body,headers={'Origin':'http://127.0.0.1:8765'})
        self.assertEqual(r.status_code,409);self.assertEqual(auth_path.read_text(),'{"existing":true}')
if __name__=='__main__':unittest.main()
