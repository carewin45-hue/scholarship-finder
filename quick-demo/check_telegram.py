import tempfile
import unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
import server
import telegram_bot as tg

PROFILE=dict(education='3rd year BE',state='Karnataka',income='200000',marks='80%',category='Not shared',gender='Not shared',religion='Not shared')
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.sent=[]
        self.hub=tg.Hub(server,Path(self.tmp.name)/'state.sqlite3',lambda c,t:self.sent.append((c,t)))
        self.settings=patch.object(tg,'config',return_value={'token':'fake','username':'TestScholarBot'});self.settings.start()
    def tearDown(self):
        self.settings.stop();self.hub.pool.shutdown();self.tmp.cleanup()
    def link(self,user='user-a',chat=123):
        result=self.hub.new_link(user,{'profile':PROFILE,'saved':[]})
        code=result['command'].split(' ',1)[1]
        self.assertTrue(self.hub.consume_link(chat,code))
        return code
    def test_scheduled_test_reminder_waits_and_sends_once(self):
        self.link()
        self.hub.handle({'message':{'chat':{'id':123,'type':'private'},'text':'/test_reminder'}})
        self.assertIn('scheduled',self.sent[-1][1]);self.sent.clear()
        with self.hub.db() as db:
            due=db.execute('select due from test_reminders').fetchone()['due']
        self.hub.deliver_tests(due-1);self.assertEqual(self.sent,[])
        self.hub.deliver_tests(due+1);self.hub.deliver_tests(due+2)
        self.assertEqual(len(self.sent),1);self.assertIn('TEST REMINDER',self.sent[0][1])

    def test_stop_cancels_scheduled_test(self):
        self.link()
        for command in ['/test_reminder','/stop']:
            self.hub.handle({'message':{'chat':{'id':123,'type':'private'},'text':command}})
        self.sent.clear();self.hub.deliver_tests(9999999999)
        self.assertEqual(self.sent,[])

    def test_link_is_one_time_and_owned(self):
        code=self.link();self.assertFalse(self.hub.consume_link(456,code))
        self.assertEqual(self.hub.account(123)['user_id'],'user-a')
        with self.hub.db() as db:
            digest=db.execute('select digest from links').fetchall()
        self.assertEqual(digest,[])
    def test_expired_link_and_cross_account(self):
        result=self.hub.new_link('user-a',{'profile':PROFILE})
        with self.hub.db() as db:db.execute('update links set expires=0')
        self.assertFalse(self.hub.consume_link(123,result['command'].split(' ',1)[1]))
        self.link()
        other=self.hub.new_link('user-b',{'profile':PROFILE})
        self.assertFalse(self.hub.consume_link(123,other['command'].split(' ',1)[1]))
    def test_private_only_and_opt_in(self):
        self.link();self.hub.handle({'message':{'chat':{'id':123,'type':'group'},'text':'/reminders_on'}})
        self.assertEqual(self.hub.account(123)['reminders'],0)
        self.hub.handle({'message':{'chat':{'id':123,'type':'private'},'text':'/reminders_on'}})
        self.assertEqual(self.hub.account(123)['reminders'],1)
        self.hub.handle({'message':{'chat':{'id':123,'type':'private'},'text':'/stop'}})
        self.assertEqual(self.hub.account(123)['reminders'],0)
    def test_reminder_dedupe_unknown_expired_off(self):
        self.link()
        items=[{'name':name,'application_deadline':deadline,'application_status':status,'applyLink':'https://example.gov.in'} for name,deadline,status in [('Soon','2026-12-09','Open now'),('Expired','2026-12-05','Open now'),('Unknown','','Dates need checking')]]
        self.hub.sync('user-a',{'profile':PROFILE,'saved':items})
        now=datetime(2026,12,6,9,5,tzinfo=tg.IST)
        self.hub.remind(now);self.assertEqual(self.sent,[])
        with self.hub.db() as db:db.execute('update accounts set reminders=1')
        with patch.object(tg.time,'sleep'):
            self.hub.remind(now);self.hub.remind(now)
        self.assertEqual(len(self.sent),1);self.assertIn('Soon',self.sent[0][1])
    def test_sync_cannot_change_chat_identity(self):
        self.link();self.hub.sync('user-b',{'profile':PROFILE,'chat_id':123,'reminders':1})
        self.assertEqual(self.hub.account(123)['user_id'],'user-a')
    def test_search_reuses_backend_and_source_links(self):
        self.link();account=self.hub.account(123)
        events=[{'type':'results','scholarships':[{'name':'Scheme A','deadline':'2026-12-31','application_status':'Open now','applyLink':'https://example.gov.in'}]}]
        with patch.object(server,'discovery_events',return_value=iter(events)):
            self.hub.search(123,account)
        self.assertIn('https://example.gov.in',' '.join(t for _,t in self.sent))
    def test_unlink_stops_access(self):
        self.link();self.hub.handle({'message':{'chat':{'id':123,'type':'private'},'text':'/unlink'}})
        self.assertIsNone(self.hub.account(123))

if __name__=='__main__':unittest.main()
