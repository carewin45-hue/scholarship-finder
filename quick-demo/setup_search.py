import getpass
import json
from pathlib import Path
path = Path(__file__).with_name('ai-config.json')
try:
    config = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
except ValueError:
    raise SystemExit('Settings are not readable. Keep a backup and run SETUP-AI.bat first.')
print('Get a free Tavily key at https://app.tavily.com')
print('Use the free Researcher plan. Keep pay-as-you-go OFF. No card is needed for the free plan.')
print('The key is hidden when pasted. Do not share it in chat.')
key = getpass.getpass('Tavily API key' + (' (Enter to keep saved key)' if config.get('tavily_api_key') else '') + ': ').strip() or config.get('tavily_api_key', '')
if not key:
    raise SystemExit('No search key entered. Settings unchanged.')
config['tavily_api_key'] = key
path.write_text(json.dumps(config), encoding='utf-8')
print('Search key saved privately. Gemini settings were preserved.')
if not config.get('api_key'):
    print('Gemini key is missing. Copy your old ai-config.json BEFORE setting up search, or run SETUP-AI.bat now.')
print('Run START-FREE-SEARCH.bat and use the new browser tab.')
