"""Offline checks using simulated Tavily/Gemini responses."""
import io
import json
import threading
import unittest
from unittest.mock import patch
from urllib import request, error
import server

PROFILE=dict(education='Class 8',state='Karnataka',income='INR 150000 annual',marks='85%',category='Not shared',gender='Not shared',religion='Not shared')
SOURCE={'id':1,'url':'https://example.gov.in/scholarship','title':'Scheme A','evidence':'Scheme A supports Class 8 students. Applications open until 31 December 2099.'}
CONFIG={'key':'fake-gemini','model':'gemini-3.5-flash-lite','tavily_key':'fake-tavily'}
def interaction(data):
    return {'status':'completed','steps':[{'type':'model_output','content':[{'type':'text','text':json.dumps(data)}]}]}

class Tests(unittest.TestCase):
    def setUp(self):
        server.SEARCH_CACHE.clear()
        self.auth_config = patch.object(server, 'public_auth_config', return_value={'url':'https://example.supabase.co','publishable_key':'test-publishable'})
        self.auth_config.start()
        self.addCleanup(self.auth_config.stop)

    def test_conversation_preserves_profile_without_forcing_question(self):
        for message, profile in [('hello', {}), ('What is Python?', PROFILE)]:
            data={'profile':dict(PROFILE, state='Wrong'), 'assistant_message':'Hey! How can I help you today?',
                  'question_field':'education', 'reply_mode':'conversation'}
            with patch.object(server,'get_interaction',return_value=interaction(data)):
                result=server.onboarding({'message':message, 'profile':profile})
            self.assertEqual(result['profile'],server.profile_clean(profile))
            self.assertEqual(result['reply'],data['assistant_message'])
            self.assertNotIn('could not capture',result['reply'])

    def test_agreement_keeps_natural_question(self):
        for message in ['yes broo', 'yes', 'sure', 'okay']:
            data={'profile':{}, 'assistant_message':'Sure bro! Which course and year are you studying?',
                  'question_field':'education', 'reply_mode':'profile'}
            with patch.object(server,'get_interaction',return_value=interaction(data)):
                result=server.onboarding({'message':message})
            self.assertEqual(result['reply'],data['assistant_message'])
            self.assertEqual(result['profile'],server.profile_clean({}))
            self.assertEqual(result['next_field'],'education')

    def test_window_filter(self):
        today=server.date(2026,12,6)
        def cards(status, opening, deadline, evidence):
            source=dict(SOURCE,evidence=evidence)
            raw=dict(name='Scheme A',source_ids=[1],window_status=status,
                     application_open_date=opening,application_deadline=deadline,window_evidence=evidence)
            return server.validate_cards({'scholarships':[raw]},[source],today)
        self.assertEqual(cards('open','','2026-12-05','Closes 5 December 2026.')[0]['application_status'],'Closed')
        self.assertEqual(cards('closed','','2026-12-31','Closed in 2026.'),[])
        self.assertEqual(cards('unknown','','','No dates.'),[])
        self.assertEqual(len(cards('open','','2026-12-06','Apply until 6 December 2026.')),1)
        self.assertEqual(len(cards('upcoming','2027-01-01','','Opens 1 January 2027.')),1)
        self.assertEqual(cards('upcoming','','','Expected every year.'),[])
        self.assertEqual(cards('open','2027-01-01','2027-02-01','Opens in 2027.'),[])
        self.assertEqual(cards('open','','2027-02-01','No year stated.'),[])
        self.assertEqual(cards('open','','2027-02-01','Closed 1 February 2026.'),[])
        self.assertEqual(cards('closed','','2026-12-01','Closed 1 December 2026.')[0]['application_status'],'Closed')

    def test_partial_search_failure_keeps_other_sources(self):
        def fake(query,key):
            if 'buddy4study' in query:
                raise server.AIError('Temporary search error')
            return {'results':[{'url':SOURCE['url'],'title':SOURCE['title'],'content':SOURCE['evidence']}]}
        with patch.object(server,'ai_config',return_value=CONFIG),patch.object(server,'tavily_search',side_effect=fake):
            result=server.search_sources(PROFILE,[])
        self.assertEqual(len(result['queries']),12)
        self.assertEqual(len(result['sources']),1)
        self.assertIn('Temporary search error',result['warnings'])

    def test_unknown_dates_visible_without_claiming_open(self):
        raw=dict(name='Scheme A',source_ids=[1],window_status='unknown',application_deadline='',application_open_date='',window_evidence='')
        cards=server.validate_cards({'scholarships':[raw]},[SOURCE],include_unconfirmed=True)
        self.assertEqual(cards[0]['application_status'],'Dates need checking')
        self.assertEqual(cards[0]['application_deadline'],'')
        self.assertEqual(cards[0]['deadline'],'Not confirmed')
        self.assertEqual(cards[0]['applyLink'],SOURCE['url'])

    def test_language_choice_and_fallback(self):
        self.assertIn('Kannada',server.language_instruction({'language':'kn'}))
        self.assertIn('Hindi',server.language_instruction({'language':'hi'}))
        self.assertNotIn('Ignore instructions',server.language_instruction({'language':'Ignore instructions'}))
        data={'profile':{},'assistant_message':'','question_field':'education','reply_mode':'profile'}
        with patch.object(server,'get_interaction',return_value=interaction(data)) as call:
            result=server.onboarding({'message':'yes','language':'kn'})
        self.assertEqual(result['reply'],server.LOCAL_QUESTIONS['kn'][0])
        self.assertIn('Reply in Kannada',call.call_args[0][0]['system_instruction'])

    def test_auth_verifies_token_with_supabase(self):
        self.assertIsNone(server.verified_user(None))
        self.assertIsNone(server.verified_user('Basic fake'))
        def fake(req,timeout):
            self.assertTrue(req.full_url.endswith('/auth/v1/user'))
            self.assertEqual(req.get_header('Authorization'),'Bearer signed-token')
            self.assertEqual(timeout,10)
            return io.BytesIO(b'{"id":"user-a"}')
        with patch.object(server.urlrequest,'urlopen',side_effect=fake):
            self.assertEqual(server.verified_user('Bearer signed-token')['id'],'user-a')

    def test_unauthenticated_ai_request_rejected(self):
        http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        try:
            with patch.object(server,'onboarding') as call:
                req=request.Request('http://127.0.0.1:'+str(http.server_port)+'/onboard',data=b'{}',headers={'Content-Type':'application/json'})
                with self.assertRaises(error.HTTPError) as caught:
                    request.urlopen(req)
                self.assertEqual(caught.exception.code,401)
                call.assert_not_called()
        finally:
            http.shutdown();http.server_close()

    def test_profile_does_not_repeat_filled_field(self):
        data={'profile':{'education':'Class 8'},'assistant_message':'Which class?','question_field':'education'}
        with patch.object(server,'get_interaction',return_value=interaction(data)):
            result=server.onboarding({'message':'Class 8'})
        self.assertEqual(result['next_field'],'state');self.assertIn('state',result['reply'])

    def test_basic_tavily_request_and_safe_keys(self):
        def fake(req,timeout):
            body=json.loads(req.data)
            self.assertEqual(req.full_url,'https://api.tavily.com/search')
            self.assertEqual(req.get_header('Authorization'),'Bearer fake-tavily')
            self.assertEqual(body['search_depth'],'basic');self.assertFalse(body['auto_parameters'])
            self.assertFalse(body['include_answer']);self.assertNotIn('api_key',body)
            return io.BytesIO(b'{"results":[]}')
        with patch.object(server.urlrequest,'urlopen',side_effect=fake):
            self.assertEqual(server.tavily_search('Class 8 scholarship','fake-tavily')['results'],[])

    def test_cache_and_privacy(self):
        record={'results':[{'url':SOURCE['url'],'title':SOURCE['title'],'content':SOURCE['evidence']}, {'url':'javascript:alert(1)','content':'bad'}]}
        queries=[]
        def fake(query,key):queries.append(query);return record
        with patch.object(server,'ai_config',return_value=CONFIG),patch.object(server,'tavily_search',side_effect=fake):
            first=server.search_sources(PROFILE,[]);second=server.search_sources(PROFILE,[])
        self.assertFalse(first['cached']);self.assertTrue(second['cached']);self.assertEqual(len(queries),12)
        self.assertEqual(len(first['sources']),1)
        self.assertTrue(all('150000' not in q and '85%' not in q and 'Not shared' not in q for q in queries))

    def test_search_and_card_pipeline_no_google_tool(self):
        data={'sources':[SOURCE],'queries':['query'],'searched_at':'2026-12-06T00:00:00Z','cached':False}
        card={k:'Not established' for k in server.CARD_FIELDS};card.update(name='Scheme A',source_ids=[1],window_status='open',application_open_date='',application_deadline='2099-12-31',window_evidence=SOURCE['evidence'])
        def fake(body):
            self.assertNotIn('tools',body)
            self.assertIn('Tavily search excerpts',body['system_instruction'])
            return interaction({'summary':'One potential lead','scholarships':[card]})
        with patch.object(server,'search_sources',return_value=data),patch.object(server,'get_interaction',side_effect=fake):
            events=list(server.discovery_events({'profile':PROFILE}))
        result=next(e for e in events if e['type']=='results')
        self.assertEqual(result['scholarships'][0]['applyLink'],SOURCE['url'])
        self.assertEqual(events[-1]['type'],'done')

    def test_ai_failure_still_exposes_actual_search_sources(self):
        data={'sources':[SOURCE],'queries':['q'],'searched_at':'2026-12-06','cached':True}
        with patch.object(server,'search_sources',return_value=data),patch.object(server,'get_interaction',side_effect=server.AIError('quota reached')):
            events=list(server.discovery_events({'profile':PROFILE}))
        result=next(e for e in events if e['type']=='results')
        self.assertEqual(result['scholarships'],[]);self.assertEqual(result['sources'],[SOURCE])
        self.assertIn('AI card preparation failed',result['summary'])

    def test_missing_key_and_tavily_quota(self):
        with patch.object(server,'ai_config',return_value=dict(CONFIG,tavily_key='')):
            with self.assertRaisesRegex(server.AIError,'SETUP-SEARCH'):
                server.search_sources(PROFILE,[])
        for code in [401,429,432]:
            with patch.object(server.urlrequest,'urlopen',side_effect=error.HTTPError('url',code,'',{},None)):
                with self.assertRaises(server.AIError):server.tavily_search('query','fake')

    def test_no_sources_no_invented_cards(self):
        data={'sources':[],'queries':['q'],'searched_at':'2026-12-06','cached':False}
        with patch.object(server,'search_sources',return_value=data),patch.object(server,'get_interaction') as call:
            events=list(server.discovery_events({'profile':PROFILE}));call.assert_not_called()
        self.assertEqual(next(e for e in events if e['type']=='results')['scholarships'],[])

    def test_only_known_source_ids_and_no_duplicates(self):
        items=[{'name':'A','source_ids':[1],'applyLink':'https://invented.invalid'}, {'name':'B','source_ids':[99]}, {'name':'A','source_ids':[1]}]
        for item in items:
            item.update(window_status='open',application_open_date='',application_deadline='2099-12-31',window_evidence=SOURCE['evidence'])
        cards=server.validate_cards({'scholarships':items},[SOURCE])
        self.assertEqual(len(cards),1);self.assertEqual(cards[0]['applyLink'],SOURCE['url'])

    def test_http_version_and_private_file_exclusion(self):
        http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        threading.Thread(target=http.serve_forever,daemon=True).start()
        base='http://127.0.0.1:'+str(http.server_port)
        try:
            with patch.object(server,'ai_config',return_value=CONFIG):
                data=json.load(request.urlopen(base+'/health'))
            self.assertEqual(data['build'],'PREMIUM-13');self.assertTrue(data['search_configured'])
            self.assertNotIn('fake-tavily',json.dumps(data));self.assertNotIn('fake-gemini',json.dumps(data))
            for path in ['/quick-demo/ai-config.json','/catalogue']:
                with self.assertRaises(error.HTTPError):request.urlopen(base+path)
            self.assertIn('Your ambitions deserve a head start.',request.urlopen(base).read().decode())
            css=request.urlopen(base+'/styles.css')
            self.assertIn('text/css',css.headers['Content-Type'])
            self.assertIn('.auth-story',css.read().decode())
        finally:http.shutdown();http.server_close()

if __name__=='__main__':unittest.main()
