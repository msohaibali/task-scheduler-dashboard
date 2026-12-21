import hashlib,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from fastapi.testclient import TestClient
from app import create_app,load_tasks,normalize_tasks
from task_dashboard.scheduler.systemd import Systemd,unit_files

class FakeSystemctl:
    """Stands in for `systemctl --user`: units maps name -> timer/service properties."""
    def __init__(self,units=None,fail=()):
        self.units=units or {};self.calls=[];self.fail=set(fail)
    def __call__(self,cmd,**kw):
        assert cmd[:2]==['systemctl','--user'],cmd
        args=cmd[2:];self.calls.append(args);out=''
        if args[0] in self.fail: return SimpleNamespace(returncode=1,stdout='',stderr='refused')
        if args[0]=='show':
            blocks=[]
            for unit_name in [a for a in args[1:] if a.endswith(('.timer','.service'))]:
                name,typ=unit_name.rsplit('.',1);props=self.units.get(name,{}).get(typ,{'LoadState':'not-found'})
                blocks.append('\n'.join(f'{k}={v}' for k,v in {'Id':unit_name,**props}.items()))
            out='\n\n'.join(blocks)+'\n'
        elif args[:2]==['enable','--now'] and args[2][:-6] not in self.units:
            self.units[args[2][:-6]]=unit()  # like systemd once a new timer is enabled
        elif args[0]=='list-unit-files':
            out=''.join(f"{n}.timer {u['timer'].get('UnitFileState','')} enabled\n" for n,u in self.units.items())
        return SimpleNamespace(returncode=0,stdout=out,stderr='')

def unit(timer_state='enabled',timer_active='active',service='inactive',last='Thu 2026-01-01 09:00:00 UTC',started='',status='0'):
    # Values as real systemd 255 prints them in `systemctl show`.
    return {'timer':{'LoadState':'loaded','ActiveState':timer_active,'UnitFileState':timer_state,'NextElapseUSecRealtime':'Fri 2026-01-02 09:00:00 UTC','LastTriggerUSec':last},
            'service':{'LoadState':'loaded','ActiveState':service,'ExecMainStartTimestamp':started,'ExecMainStatus':status}}

class TestSystemdBackend(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.dir=Path(self.tmp.name)/'units'
    def backend(self,units=None,fail=()):
        self.fake=FakeSystemctl(units,fail);return Systemd(run=self.fake,unit_dir=self.dir)
    def test_status_mapping(self):
        b=self.backend({'ready':unit(),'busy':unit(service='activating'),'off':unit(timer_state='disabled',timer_active='inactive'),'never':unit(last=''),
                        'manual':unit(last='',started='Mon 2026-12-21 14:48:53 UTC',status='2'),'epoch':unit(last='@1767254400')})
        rows={r['id']:r for r in b({'operation':'list','tasks':[{'id':n,'name':n} for n in ('ready','busy','off','never','gone','manual','epoch')]})}
        self.assertEqual((rows['ready']['last_run'],rows['ready']['next_run']),('2026-01-01 09:00:00','2026-01-02 09:00:00'))
        self.assertEqual((rows['manual']['last_run'],rows['manual']['last_result']),('2026-12-21 14:48:53',2))  # Run now, not the timer
        self.assertRegex(rows['epoch']['last_run'],r'^2026-01-0[12] ')
        self.assertEqual(rows['ready']['state'],'Ready');self.assertEqual(rows['ready']['last_result'],0);self.assertTrue(rows['ready']['enabled'])
        self.assertRegex(rows['ready']['last_run'],r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$');self.assertEqual(rows['ready']['multiple_instances'],'IgnoreNew')
        self.assertEqual(rows['busy']['state'],'Running');self.assertEqual(rows['off']['state'],'Disabled');self.assertFalse(rows['off']['enabled'])
        self.assertIsNone(rows['never']['last_run']);self.assertIsNone(rows['never']['last_result']);self.assertEqual(rows['gone']['state'],'Unavailable')
    def test_operations_and_guards(self):
        b=self.backend({'ready':unit(),'busy':unit(service='active')})
        t=lambda n:{'id':n,'name':n}
        b({'operation':'run','task':t('ready')});self.assertIn(['start','--no-block','ready.service'],self.fake.calls)
        for op,name,msg in [('run','busy','already running'),('stop','ready','not running'),('disable','busy','Stop running'),('run','gone','not found')]:
            with self.assertRaisesRegex(RuntimeError,msg):b({'operation':op,'task':t(name)})
        b({'operation':'stop','task':t('busy')});b({'operation':'enable','task':t('ready')});b({'operation':'disable','task':t('ready')})
        self.assertIn(['stop','busy.service'],self.fake.calls);self.assertIn(['enable','--now','ready.timer'],self.fake.calls);self.assertIn(['disable','--now','ready.timer'],self.fake.calls)
    def test_discover(self):
        rows=self.backend({'a':unit(),'b':unit(timer_state='disabled')})({'operation':'discover'})
        self.assertEqual(rows,[{'path':'','name':'a','state':'Ready'},{'path':'','name':'b','state':'Disabled'}])
    def test_unit_files(self):
        svc,tmr=unit_files('x','Cost 100%',{'program':'/opt/my tools/run.sh','arguments':'--home $HOME --pct 5%','working_dir':'/opt/my tools','trigger':'weekly','start':'2027-01-04T02:30','days':['Monday','Friday']})
        self.assertIn('ExecStart="/opt/my tools/run.sh" --home $$HOME --pct 5%%\n',svc);self.assertIn('WorkingDirectory=/opt/my tools\n',svc);self.assertIn('Description=Cost 100%% (Task',svc)
        self.assertIn('OnCalendar=Mon,Fri *-*-* 02:30:00\nPersistent=true\n',tmr);self.assertIn('WantedBy=timers.target',tmr)
        _,once=unit_files('x','x',{'program':'/bin/true','trigger':'once','start':'2027-01-04T09:00','repeat_minutes':15})
        self.assertIn('OnCalendar=2027-01-04 09:00:00\n',once);self.assertIn('OnUnitActiveSec=15min',once)
        _,boot=unit_files('x','x',{'program':'/bin/true','trigger':'startup'});self.assertIn('OnStartupSec=1min',boot);self.assertNotIn('OnCalendar',boot)
    def test_create_and_cleanup(self):
        b=self.backend();spec={'program':'/bin/true','arguments':'','working_dir':None,'trigger':'daily','start':'2027-01-04T09:00','days':[],'repeat_minutes':None}
        b({'operation':'create','task':{'name':'taskdashboard-job','label':'Job'},'spec':spec})
        self.assertTrue((self.dir/'taskdashboard-job.service').exists());self.assertEqual(self.fake.calls[-2:],[['daemon-reload'],['enable','--now','taskdashboard-job.timer']])
        with self.assertRaisesRegex(RuntimeError,'already exists'):b({'operation':'create','task':{'name':'taskdashboard-job','label':'Job'},'spec':spec})
        b2=self.backend(fail={'enable'})
        with self.assertRaisesRegex(RuntimeError,'refused'):b2({'operation':'create','task':{'name':'other','label':'O'},'spec':spec})
        self.assertFalse((self.dir/'other.service').exists());self.assertFalse((self.dir/'other.timer').exists())

class TestSystemdDashboard(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);d=Path(self.tmp.name)
        self.cfg=d/'config.json';self.cfg.write_text(json.dumps({'tasks':[]}))
        self.fake=FakeSystemctl({'backup':unit()});backend=Systemd(run=self.fake,unit_dir=d/'units')
        s=b'x'*32;auth={'salt':s.hex(),'hash':hashlib.pbkdf2_hmac('sha256',b'long-test-password',s,600000).hex()}
        self.c=TestClient(create_app(load_tasks(self.cfg,'systemd'),auth,d/'a.sqlite3',backend,config_path=self.cfg,allow_create=True),base_url='http://127.0.0.1:8765')
        r=self.c.post('/api/login',json={'password':'long-test-password'},headers={'Origin':'http://127.0.0.1:8765'})
        self.h={'Origin':'http://127.0.0.1:8765','X-CSRF-Token':r.json()['csrf']}
    def post(self,url,task): return self.c.post(url,json={'password':'long-test-password','task':task},headers=self.h)
    def test_add_run_and_create(self):
        self.assertEqual(self.c.get('/api/config/tasks').json()['platform'],'systemd')
        self.assertEqual(self.post('/api/config/tasks',{'label':'Backup','path':'\\\\','name':'backup'}).status_code,422)
        self.assertEqual(self.post('/api/config/tasks',{'label':'Backup','path':'','name':'backup.timer'}).status_code,422)
        r=self.post('/api/config/tasks',{'label':'Backup','path':'','name':'backup'});self.assertEqual(r.status_code,201,r.text)
        t=self.c.get('/api/tasks').json()['tasks'][0];self.assertEqual((t['state'],t['path'],t['name']),('Ready','','backup'))
        r=self.c.post('/api/tasks/backup/run',headers=self.h);self.assertEqual(r.status_code,200);self.assertIn('systemd',r.json()['message'])
        ok={'label':'Nightly','name':'Nightly','program':'/home/op/backup.sh','trigger':'daily','start':'2027-01-04T02:30'}
        for bad,msg in [(dict(ok,trigger='logon'),'not available on Linux'),(dict(ok,program='C:\\\\x.exe'),'full path'),(dict(ok,repeat_minutes=5),'only with Once'),(dict(ok,name='a/b'),'timer name')]:
            r=self.post('/api/windows-tasks',bad);self.assertEqual(r.status_code,422,bad);self.assertIn(msg,r.json()['detail'])
        self.fake.units['taskdashboard-Nightly']=unit()  # what systemd reports once enable --now has run
        r=self.post('/api/windows-tasks',ok);self.assertEqual(r.status_code,409,r.text)  # already loaded counts as existing
        del self.fake.units['taskdashboard-Nightly']
        r=self.post('/api/windows-tasks',ok);self.assertEqual(r.status_code,201,r.text)
        self.assertEqual((r.json()['name'],r.json()['path']),('taskdashboard-Nightly',''))
        self.assertIn('OnCalendar=*-*-* 02:30:00',(Path(self.tmp.name)/'units'/'taskdashboard-Nightly.timer').read_text())
        self.assertEqual([t['name'] for t in json.loads(self.cfg.read_text())['tasks']],['backup','taskdashboard-Nightly'])
    def test_normalize_kinds_do_not_mix(self):
        with self.assertRaises(ValueError):normalize_tasks([{'id':'a','label':'A','path':'','name':'backup'}])
        with self.assertRaises(ValueError):normalize_tasks([{'id':'a','label':'A','path':'\\\\','name':'Job'}],'systemd')
        self.assertEqual(normalize_tasks([{'id':'a','label':'A','path':'','name':'backup'}],'systemd')['a']['path'],'')

if __name__=='__main__':unittest.main()
