import copy,json,sys,tempfile,unittest,uuid,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'Engine'))
from common import canonical,digest,uid
from repository import Repository
import importing,research

class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.repo=Repository(self.root/'Library')
        self.project=research.save_record(self.repo,'projects',{'name':'Synthetic project','project_code':'PROJECT-1'})['id']
        self.person=research.save_record(self.repo,'people',{'display_name':'Participant','external_reference':'study:P01'})['id']
        self.guide=research.save_record(self.repo,'people',{'display_name':'Guide','external_reference':'study:G01'})['id']
        self.origin=str(uuid.uuid4()).upper()
        self.content={'speakers':[{'id':'G','label':'Guide','role':'Interviewer'},{'id':'P','label':'Participant','role':'Participant'}],'passages':[{'id':'T1','speaker_id':'G','text':'What happened?','segment_ids':['S1'],'timestamp_label':'00:00','recording_link':True,'start':0,'end':4},{'id':'T2','speaker_id':'P','text':'I chose 🧭.  Cafe\u0301.\r\nI tried again.','segment_ids':['S2'],'timestamp_label':'00:05','recording_link':True,'start':5,'end':9}]}
        self.path=self.root/'handoff.json'
    def tearDown(self):self.repo.close();self.temp.cleanup()
    def write(self,metadata=None,variant='original',version=None,content=None):
        c=canonical(content or self.content);m=canonical(metadata or {})
        obj={'format':'verbatim-transcript-handoff','schema_version':1,'export_id':uid(),'exported_at':'2026-10-17T12:00:00Z','exporter':{'application':'Verbatim','version':'0.18.0','build':'40'},'origin_recording_id':self.origin,'transcript_id':'original' if variant=='original' else version or str(uuid.uuid4()).upper(),'variant':variant,'title':'Synthetic transcript','completeness':'complete','canonical_content':c,'content_sha256':digest(c),'revision_id':'sha256:'+digest(c),'canonical_research':m,'research_sha256':digest(m)}
        if variant=='deidentified':obj['parent_transcript_id']='original'
        self.path.write_text(canonical(obj));return obj
    def request(self,path=None,**extra):
        data=importing.inspect(path or self.path)
        speakers={s['id']:{'role':s['role'],'person_id':self.person if s['role']=='participant' else self.guide} for s in data['speakers']}
        return {'path':str(path or self.path),'project_id':self.project,'confirmed_content':True,'speakers':speakers}|extra
    def test_lossless_source_order_and_raw_archive(self):
        self.write();raw=self.path.read_bytes();out=importing.import_transcript(self.repo,self.request())
        rows=self.repo.rows('SELECT * FROM passages WHERE transcript_revision_id=(SELECT current_revision_id FROM transcripts WHERE id=?) ORDER BY sequence',(out['transcript_id'],))
        self.assertEqual([r['full_text'] for r in rows],[p['text'] for p in self.content['passages']])
        self.assertEqual([r['source_turn_id'] for r in rows],['T1','T2'])
        receipt=self.repo.one('SELECT * FROM import_receipts');self.assertEqual(self.repo.read_asset(receipt['source_asset_id']),raw)
        self.assertEqual(rows[1]['timestamp_label'],'00:05');self.assertEqual(rows[1]['start_seconds'],5)
    def test_metadata_only_reimport_reuses_and_retains_new_receipt(self):
        self.write({'session_number':'03'});first=importing.import_transcript(self.repo,self.request(session_number='03'))
        before=self.repo.rows('SELECT * FROM blocks');self.write({'session_number':'04'})
        again=importing.import_transcript(self.repo,self.request(session_number='04'))
        self.assertTrue(again['reused']);self.assertEqual(first['preparation_id'],again['preparation_id']);self.assertEqual(before,self.repo.rows('SELECT * FROM blocks'))
        self.assertEqual(self.repo.one('SELECT count(*) n FROM transcript_revisions')['n'],1)
        self.assertEqual(self.repo.one('SELECT count(*) n FROM import_receipts')['n'],2)
        self.assertEqual(self.repo.one('SELECT session_number FROM sessions')['session_number'],'03')
        importing.import_transcript(self.repo,self.request(session_number='04',update_session_details=True))
        self.assertEqual(self.repo.one('SELECT session_number FROM sessions')['session_number'],'04')
    def test_changed_source_retains_old_preparation(self):
        self.write();first=importing.import_transcript(self.repo,self.request());old=self.repo.rows('SELECT * FROM blocks WHERE preparation_id=?',(first['preparation_id'],))
        self.content['passages'][1]['text']='I changed my response.';self.write();again=importing.import_transcript(self.repo,self.request())
        self.assertFalse(again['reused']);self.assertEqual(first['transcript_id'],again['transcript_id']);self.assertNotEqual(first['preparation_id'],again['preparation_id'])
        self.assertEqual(old,self.repo.rows('SELECT * FROM blocks WHERE preparation_id=?',(first['preparation_id'],)))
    def test_deidentified_variant_cannot_replace_original(self):
        self.write();first=importing.import_transcript(self.repo,self.request());self.write(variant='deidentified')
        with self.assertRaisesRegex(ValueError,'separate transcripts'):importing.import_transcript(self.repo,self.request(existing_transcript_id=first['transcript_id']))
        other=importing.import_transcript(self.repo,self.request());self.assertNotEqual(first['transcript_id'],other['transcript_id'])
        self.assertEqual(self.repo.one('SELECT count(*) n FROM transcripts')['n'],2)
    def test_reference_suggestions_require_exact_unique_reference_not_name(self):
        self.write({'reference_namespace':'study','project_reference':'PROJECT-1','speaker:P':'P01','session_date':'2026-10-17','session_type':'Interview','session_number':'03'})
        preview=importing.preview(self.repo,self.path);suggest=preview['research_suggestions'];self.assertEqual(suggest['project_id'],self.project);self.assertEqual(suggest['people'],{'P':self.person});self.assertEqual(suggest['occurred_on'],'2026-10-17')
        research.save_record(self.repo,'people',{'display_name':'Someone else','external_reference':'study:P01'})
        self.assertEqual(importing.preview(self.repo,self.path)['research_suggestions']['people'],{})
        self.write();self.assertEqual(importing.preview(self.repo,self.path)['research_suggestions']['people'],{})
    def test_person_reference_from_another_study_is_not_prefilled(self):
        other=research.save_record(self.repo,'projects',{'name':'Other study'})['id']
        self.repo.db.execute('INSERT INTO project_people(project_id,person_id,project_person_code,role) VALUES (?,?,?,?)',(other,self.person,'P01','participant'));self.repo.db.commit()
        self.write({'reference_namespace':'study','project_reference':'PROJECT-1','speaker:P':'P01'})
        self.assertEqual(importing.preview(self.repo,self.path)['research_suggestions']['people'],{})
    def test_tamper_unknown_schema_duplicates_and_invalid_times_fail(self):
        obj=self.write();obj['canonical_content']+=' ';self.path.write_text(canonical(obj))
        with self.assertRaisesRegex(ValueError,'integrity'):importing.inspect(self.path)
        obj=self.write();obj['schema_version']=2;self.path.write_text(canonical(obj))
        with self.assertRaisesRegex(ValueError,'schema'):importing.inspect(self.path)
        obj=self.write();obj['canonical_content']='{"speakers":[],"speakers":[]}';obj['content_sha256']=digest(obj['canonical_content']);obj['revision_id']='sha256:'+obj['content_sha256'];self.path.write_text(canonical(obj))
        with self.assertRaisesRegex(ValueError,'Duplicate JSON'):importing.inspect(self.path)
        bad=copy.deepcopy(self.content);bad['passages'][0]['end']=-1;self.write(content=bad)
        with self.assertRaisesRegex(ValueError,'interval'):importing.inspect(self.path)
        bad=copy.deepcopy(self.content);bad['passages'][1]['segment_ids']=['S1'];self.write(content=bad)
        with self.assertRaisesRegex(ValueError,'segment'):importing.inspect(self.path)
    def test_explicit_legacy_link_remains_known_next_time(self):
        self.write();first=importing.import_transcript(self.repo,self.request())
        self.origin=str(uuid.uuid4()).upper();self.write()
        linked=importing.import_transcript(self.repo,self.request(existing_transcript_id=first['transcript_id']))
        self.assertTrue(linked['reused']);self.assertEqual(importing.preview(self.repo,self.path)['existing_transcript']['id'],first['transcript_id'])
    def test_real_swift_exporter_fixtures(self):
        directory=Path(os.environ.get('VERBATIM_HANDOFF_FIXTURES',ROOT/'Tests/Fixtures/Handoff'))
        for name in ['original.json','deidentified.json','revised.json']:self.assertTrue((directory/name).is_file(),'Generate Swift handoff fixtures before this cross-app check.')
        original=directory/'original.json';deid=directory/'deidentified.json';changed=directory/'revised.json'
        a=importing.import_transcript(self.repo,self.request(original));again=importing.import_transcript(self.repo,self.request(original));b=importing.import_transcript(self.repo,self.request(deid));c=importing.import_transcript(self.repo,self.request(changed))
        self.assertTrue(again['reused']);self.assertNotEqual(a['transcript_id'],b['transcript_id']);self.assertEqual(a['transcript_id'],c['transcript_id']);self.assertNotEqual(a['preparation_id'],c['preparation_id'])
        self.assertNotIn(b'PrivateAlice',deid.read_bytes());self.assertNotIn(b'PRIVATE-AUDIO',deid.read_bytes())

if __name__=='__main__':unittest.main()
