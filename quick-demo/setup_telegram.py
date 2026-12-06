"""Private local configuration. Never send your bot token in chat."""
import getpass
import json
import os
from pathlib import Path
from urllib import request

print('Paste your BotFather token below. Input is hidden.')
token = getpass.getpass('Telegram bot token: ').strip()
if not token or ':' not in token:
    raise SystemExit('Invalid token format. Run setup again.')
try:
    req = request.Request('https://api.telegram.org/bot'+token+'/getMe', data=b'{}', headers={'Content-Type':'application/json'})
    with request.urlopen(req, timeout=15) as response:
        result = json.load(response)
    bot = result.get('result') or {}
    if not result.get('ok') or not bot.get('username'):
        raise ValueError()
except Exception:
    raise SystemExit('Could not verify the bot. Check token and internet, then retry. Token was not saved.') from None
path = Path(__file__).with_name('telegram-config.json')
path.write_text(json.dumps({'token':token,'username':bot['username']}), encoding='utf-8')
try:
    os.chmod(path,0o600)
except OSError:
    pass
print('Configured @'+bot['username']+'. Keep telegram-config.json private. Restart the ScholarSync server.')
