"""Local Telegram integration. No privileged Supabase key is needed."""
import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib import request, error

ROOT = Path(__file__).parent
IST = timezone(timedelta(hours=5, minutes=30))


def config():
    try:
        data = json.loads((ROOT / 'telegram-config.json').read_text())
    except (OSError, ValueError):
        data = {}
    return {'token': os.environ.get('TELEGRAM_BOT_TOKEN') or data.get('token', ''),
            'username': os.environ.get('TELEGRAM_BOT_USERNAME') or data.get('username', '')}


class Hub:
    def __init__(self, core, path=None, sender=None):
        self.core = core
        self.path = path or ROOT / 'telegram-state.sqlite3'
        self.sender = sender
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.lock = threading.Lock()
        self.busy = set()
        self.last_search = {}
        self.stop_event = threading.Event()
        with self.db() as db:
            db.executescript('''
            create table if not exists links (digest text primary key, user_id text not null, expires real not null);
            create table if not exists accounts (user_id text primary key, chat_id integer unique, profile text not null,
                saved text not null, language text not null, reminders integer not null default 0,
                synced real not null, results text not null default '[]');
            create table if not exists deliveries (chat_id integer, deadline text, name text, day text,
                primary key(chat_id,deadline,name,day));
            create table if not exists test_reminders (chat_id integer primary key, user_id text not null, due real not null);
            create table if not exists metadata (key text primary key, value integer);
            ''')

    def db(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    def api(self, method, payload):
        token = config()['token']
        if not token:
            raise RuntimeError('Run SETUP-TELEGRAM.bat first.')
        req = request.Request('https://api.telegram.org/bot' + token + '/' + method,
                              data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'})
        try:
            with request.urlopen(req, timeout=35) as response:
                data = json.load(response)
            if not data.get('ok'):
                raise RuntimeError('Telegram rejected the request. Check bot settings.')
            return data.get('result')
        except (error.URLError, ValueError, TimeoutError):
            # Never include request URLs: Telegram URLs contain the secret token.
            raise RuntimeError('Telegram request failed. Check your token, internet and bot access.') from None

    def send(self, chat, text):
        if self.sender:
            return self.sender(chat, text)
        # Plain text prevents source snippets from injecting markup or mentions.
        for part in [text[i:i+3800] for i in range(0, len(text), 3800)][:3]:
            self.api('sendMessage', {'chat_id': chat, 'text': part,
                                    'link_preview_options': {'is_disabled': True}})

    def sync(self, user_id, payload):
        profile = self.core.profile_clean(payload.get('profile') or {})
        saved = payload.get('saved') or []
        if not isinstance(saved, list):
            raise ValueError('Invalid saved scholarships')
        clean = []
        for s in saved[:200]:
            if isinstance(s, dict) and s.get('name'):
                clean.append({'name': str(s['name'])[:240], 'deadline': str(s.get('application_deadline') or '')[:10],
                              'url': self.core.safe_url(s.get('applyLink')) or '',
                              'status': str(s.get('application_status') or '')[:40]})
        language = payload.get('language') if payload.get('language') in ['en', 'kn', 'hi'] else 'en'
        with self.db() as db:
            db.execute('''insert into accounts(user_id,profile,saved,language,synced) values(?,?,?,?,?)
                on conflict(user_id) do update set profile=excluded.profile,saved=excluded.saved,
                language=excluded.language,synced=excluded.synced''',
                (user_id, json.dumps(profile), json.dumps(clean), language, time.time()))

    def new_link(self, user_id, payload):
        if not config()['token'] or not config()['username']:
            raise ValueError('Run SETUP-TELEGRAM.bat, then restart the server.')
        self.sync(user_id, payload)
        code = secrets.token_urlsafe(24)
        with self.db() as db:
            db.execute('delete from links where user_id=? or expires<?', (user_id, time.time()))
            db.execute('insert into links values(?,?,?)', (hashlib.sha256(code.encode()).hexdigest(), user_id, time.time()+600))
        return {'url': 'https://t.me/' + config()['username'] + '?start=' + code,
                'command': '/link ' + code, 'expires_minutes': 10}

    def consume_link(self, chat, code):
        with self.db() as db:
            db.execute('begin immediate')
            row = db.execute('select * from links where digest=? and expires>?',
                             (hashlib.sha256(code.encode()).hexdigest(), time.time())).fetchone()
            if not row:
                return False
            existing = db.execute('select user_id from accounts where chat_id=?', (chat,)).fetchone()
            if existing and existing['user_id'] != row['user_id']:
                return False
            db.execute('update accounts set chat_id=?,reminders=0 where user_id=?', (chat, row['user_id']))
            db.execute('delete from links where user_id=?', (row['user_id'],))
            return True

    def account(self, chat):
        with self.db() as db:
            return db.execute('select * from accounts where chat_id=?', (chat,)).fetchone()

    def handle(self, update):
        msg = update.get('message') or {}
        chat_data = msg.get('chat') or {}
        if chat_data.get('type') != 'private' or not isinstance(msg.get('text'), str):
            return
        chat, text = chat_data.get('id'), msg['text'].strip()[:2000]
        command, _, argument = text.partition(' ')
        command = command.split('@')[0].lower()
        if command in ['/start', '/link'] and argument:
            ok = self.consume_link(chat, argument.strip())
            self.send(chat, 'Account linked! Use /search, /saved or /reminders_on. Reminders are OFF until you enable them.' if ok else 'Link expired or invalid. Generate a new link in the website. If another account is linked, use /unlink first.')
            return
        account = self.account(chat)
        if not account:
            self.send(chat, 'Hi! In the ScholarSync website, sign in and click Connect Telegram. Open its link to connect your account. Never send your password here.')
            return
        if command in ['/stop', '/reminders_off']:
            with self.db() as db:
                db.execute('update accounts set reminders=0 where chat_id=?', (chat,))
                db.execute('delete from test_reminders where chat_id=?', (chat,))
            self.send(chat, 'Deadline reminders are OFF. Use /reminders_on to enable them again.')
        elif command == '/unlink':
            with self.db() as db:
                db.execute('delete from test_reminders where chat_id=?', (chat,))
                db.execute('delete from accounts where chat_id=?', (chat,))
                db.execute('delete from deliveries where chat_id=?', (chat,))
            self.send(chat, 'Telegram account unlinked and local snapshot removed. Your website account is unchanged.')
        elif command == '/test_reminder':
            with self.db() as db:
                inserted = db.execute('insert or ignore into test_reminders values(?,?,?)',
                                      (chat, account['user_id'], time.time()+60)).rowcount
            self.send(chat, 'Test reminder scheduled for about 1 minute from now. Keep the server and internet running. This is a demo message, not a real scholarship deadline. /stop cancels it.' if inserted else 'A test reminder is already queued. Keep the server running for about a minute.')
        elif command == '/reminders_on':
            with self.db() as db:
                db.execute('update accounts set reminders=1 where chat_id=?', (chat,))
            self.send(chat, 'Reminders ON: saved deadlines 3 days before, 1 day before, and on the closing day, after 9 AM India time. Dates use your latest website sync. Keep the server running; sync the website after changing saved items. /stop disables reminders.')
        elif command == '/saved':
            items = json.loads(account['saved'])
            self.send(chat, 'Saved scholarships (latest website sync):\n' + ('\n\n'.join(s['name'] + '\nDeadline: ' + (s['deadline'] or 'Not confirmed') + '\n' + s['url'] for s in items[:10]) if items else 'None yet. Save scholarships in the website and click Sync Telegram.'))
        elif command == '/search':
            profile = json.loads(account['profile'])
            if self.core.next_field(profile):
                self.send(chat, 'Complete your profile in the website, then click Sync Telegram first.')
                return
            with self.lock:
                if chat in self.busy or time.time()-self.last_search.get(chat, 0)<60:
                    self.send(chat, 'A search is running or just finished. Wait a minute before searching again.')
                    return
                self.busy.add(chat)
                self.last_search[chat] = time.time()
            self.send(chat, 'Searching scholarships using your saved profile. This may take a few minutes.')
            self.pool.submit(self.search, chat, account)
        elif command == '/results':
            self.send_results(chat, json.loads(account['results']))
        else:
            self.send(chat, 'Hi! Commands:\n/search — search using your saved profile\n/results — latest results\n/saved — website shortlist\n/reminders_on — enable deadline alerts\n/test_reminder — test a scheduled alert in 1 minute\n/stop — disable alerts\n/unlink — disconnect account\nSearch results are leads; check each source before applying.')

    def search(self, chat, account):
        try:
            result = None
            for event in self.core.discovery_events({'profile': json.loads(account['profile']), 'language': account['language']}):
                if event.get('type') == 'results':
                    result = event
            cards = (result or {}).get('scholarships', [])
            with self.db() as db:
                # Never send a background result after a user has unlinked.
                current = db.execute('select * from accounts where chat_id=? and user_id=?', (chat, account['user_id'])).fetchone()
                if not current:
                    return
                db.execute('update accounts set results=? where chat_id=?', (json.dumps(cards[:40]), chat))
            self.send_results(chat, cards)
            if not cards:
                self.send(chat, str((result or {}).get('summary') or 'No scholarship cards were returned.')[:1400])
        except Exception:
            self.send(chat, 'Search could not finish. Check Gemini/Tavily settings or quota in the website, then retry /search.')
        finally:
            with self.lock:
                self.busy.discard(chat)

    def send_results(self, chat, cards):
        if not cards:
            self.send(chat, 'No latest results. Use /search to search with your saved profile.')
            return
        ordered = sorted(cards, key=lambda s: {'Open now': 0, 'Upcoming': 1, 'Dates need checking': 2, 'Closed': 3}.get(s.get('application_status'), 4))
        for start in range(0, min(9, len(ordered)), 3):
            self.send(chat, '\n\n'.join(s['name'] + '\n' + s.get('application_status', 'Dates need checking') + ' | Deadline: ' + s.get('deadline', 'Not confirmed') + '\n' + s.get('applyLink', '') for s in ordered[start:start+3]))
        self.send(chat, f'{len(cards)} leads found; showing up to 9. Save scholarships in the website for reminders.')

    def remind(self, now=None):
        now = now or datetime.now(IST)
        if now.hour < 9:
            return
        today = now.date()
        with self.db() as db:
            accounts = db.execute('select * from accounts where reminders=1 and chat_id is not null').fetchall()
        for account in accounts:
            for item in json.loads(account['saved']):
                try:
                    deadline = date.fromisoformat(item['deadline'])
                except (ValueError, TypeError):
                    continue
                if (deadline-today).days not in (3, 1, 0) or item['status'] != 'Open now':
                    continue
                key = (account['chat_id'], deadline.isoformat(), item['name'], today.isoformat())
                with self.db() as db:
                    inserted = db.execute('insert or ignore into deliveries values(?,?,?,?)', key).rowcount
                if not inserted:
                    continue
                try:
                    # Recheck opt-in immediately before sending.
                    current = self.account(account['chat_id'])
                    if not current or not current['reminders']:
                        continue
                    self.send(account['chat_id'], 'Scholarship deadline reminder\n' + item['name'] + '\nSaved deadline: ' + deadline.isoformat() + '\n' + item['url'] + '\nCheck the provider for any extension. /stop disables alerts.')
                except Exception:
                    with self.db() as db:
                        db.execute('delete from deliveries where chat_id=? and deadline=? and name=? and day=?', key)
                time.sleep(1)

    def deliver_tests(self, now=None):
        now = time.time() if now is None else now
        with self.db() as db:
            rows = db.execute('select * from test_reminders where due<=?', (now,)).fetchall()
        for row in rows:
            current = self.account(row['chat_id'])
            if not current or current['user_id'] != row['user_id']:
                with self.db() as db:
                    db.execute('delete from test_reminders where chat_id=?', (row['chat_id'],))
                continue
            try:
                self.send(row['chat_id'], 'TEST REMINDER — Demo only\nYour sample scholarship closes tomorrow.\nThis is a test of scheduled Telegram delivery. No real deadline was changed. Real alerts use confirmed deadlines in your synced saved list. Keep the server running for real reminders.')
            except Exception:
                # Retry after the next poll; retain the job on network failure.
                continue
            with self.db() as db:
                db.execute('delete from test_reminders where chat_id=? and user_id=? and due=?',
                           (row['chat_id'], row['user_id'], row['due']))

    def run(self):
        with self.db() as db:
            row = db.execute("select value from metadata where key='offset'").fetchone()
        offset = row['value'] if row else 0
        last_reminder = 0
        while not self.stop_event.is_set():
            try:
                updates = self.api('getUpdates', {'offset': offset, 'timeout': 20, 'allowed_updates': ['message']})
                for update in updates or []:
                    self.handle(update)
                    offset = update['update_id'] + 1
                    with self.db() as db:
                        db.execute("insert into metadata values('offset',?) on conflict(key) do update set value=excluded.value", (offset,))
                self.deliver_tests()
                if time.time()-last_reminder > 600:
                    self.remind()
                    last_reminder = time.time()
            except Exception:
                print('Telegram connection paused; check token, internet, or a second running bot instance.', flush=True)
                self.stop_event.wait(10)

    def start(self):
        if config()['token']:
            threading.Thread(target=self.run, daemon=True).start()
