"""Configure a developer-owned Supabase project. No service-role key needed."""
import json
import re
from pathlib import Path
url = input('Supabase Project URL (https://your-project.supabase.co): ').strip().rstrip('/')
key = input('Supabase publishable key (sb_publishable_...): ').strip()
if not re.fullmatch(r'https://[a-z0-9-]+\.supabase\.co', url):
    raise SystemExit('Use the base Supabase project URL without /rest/v1/.')
if not key.startswith('sb_publishable_'):
    raise SystemExit('Use a publishable key. Never use a secret or service-role key here.')
p = Path(__file__).with_name('supabase-config.json')
p.write_text(json.dumps({'url':url,'publishable_key':key}), encoding='utf-8')
print('Supabase configured. No user account was created. Restart the demo server.')
