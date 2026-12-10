import getpass, hashlib, hmac, json, secrets
from pathlib import Path
ROOT=Path(__file__).resolve().parent
if not (ROOT/'config.json').exists():
    (ROOT/'config.json').write_text(json.dumps({'tasks': []}, indent=2)+'\n', encoding='utf-8')
    print('Created config.json. Sign in to the dashboard and use Manage tasks to add your jobs.')
if (ROOT/'auth.json').exists() and input('Replace existing application password? [y/N] ').lower()!='y':
    raise SystemExit('Existing password retained.')
while True:
    p=getpass.getpass('New application password (at least 14 characters): ')
    if len(p)<14 or len(p)>256:
        print('Use 14–256 characters.'); continue
    if not hmac.compare_digest(p.encode(),getpass.getpass('Confirm password: ').encode()):
        print('Passwords do not match.'); continue
    break
salt=secrets.token_bytes(32)
(ROOT/'auth.json').write_text(json.dumps({'salt':salt.hex(),'hash':hashlib.pbkdf2_hmac('sha256',p.encode(),salt,600000).hex()}), encoding='utf-8')
print('Password saved. Restart the application after password changes.')
