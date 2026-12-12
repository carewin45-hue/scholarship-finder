import getpass
import json
from pathlib import Path
path = Path(__file__).with_name('ai-config.json')
try:
    config = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
except ValueError:
    raise SystemExit('Settings are not readable. Keep a backup before replacing them.')
print('Use your existing Gemini API key. Do not share it in chat.')
key = getpass.getpass('Gemini key' + (' (Enter to keep saved key)' if config.get('api_key') else '') + ': ').strip() or config.get('api_key', '')
if not key:
    raise SystemExit('No key entered. Settings unchanged.')
model = input('Chat model [gemini-3.5-flash-lite]: ').strip() or 'gemini-3.5-flash-lite'
config.update(api_key=key, model=model)
path.write_text(json.dumps(config), encoding='utf-8')
print('Gemini saved. Tavily settings were preserved. Run START-FREE-SEARCH.bat.')
