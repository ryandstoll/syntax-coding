"""Research profiles, relationship identity, typed attributes, migration and export scope."""
import json,sqlite3,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'Engine'))
from common import uid,now,canonical
from repository import Repository
import research,exporting,results
from test_pipeline import Fixture

class ResearchTests(unittest.TestCase):
    def setUp(self):
        base=ROOT/'Verification'/'Test Work';base.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=base);self.f=Fixture(self.temp.name);self.repo=self.f.repo
    def tearDown(self):self.f.close();self.temp.cleanup()
    def field(self,key,kind='people',typ='text',project=None,**extra):
        request={'project_id':project or self.f.project,'target_kind':kind,'field_key':key,'label':key,'data_type':typ}|extra
        return research.save_field(self.repo,request)['id']
    def profile(self,**extra):
        return {'kind':'people','fields':{'id':self.f.person,'display_name':'Synthetic participant'},'affiliations':[],'memberships':[],'research_values':[]}|extra
    def membership(self):
        return self.repo.one('SELECT * FROM project_people WHERE person_id=?',(self.f.person,))
    def test_profile_saves_new_linked_organization_and_relationships_once(self):
        person,org,aff,member=[uid() for _ in range(4)]
        result=research.save_profile(self.repo,{'kind':'people','new_id':person,'fields':{'display_name':'New synthetic person','notes':'Profile note'},
            'related_records':[{'kind':'organizations','id':org,'fields':{'name':'New synthetic organization','organization_type':'Nonprofit','industry':'Education','location':'Arizona'}}],
            'affiliations':[{'id':aff,'organization_id':org,'role':'employee','job_title':'Research lead','department':'Learning','starts_on':'2025-01-01','ends_on':'','notes':'Affiliation note'}],
            'memberships':[{'id':member,'project_id':self.f.project,'role':'participant','code':'P-NEW','cohort':'C1','starts_on':'2025-02-01','notes':'Membership note'}]})
        self.assertEqual(result['id'],person)
        self.assertEqual(self.repo.one('SELECT * FROM organizations WHERE id=?',(org,))['industry'],'Education')
        self.assertEqual(self.repo.one('SELECT * FROM affiliations WHERE id=?',(aff,))['job_title'],'Research lead')
        self.assertEqual(self.repo.one('SELECT * FROM project_people WHERE id=?',(member,))['notes'],'Membership note')
    def test_failed_profile_rolls_back_identity_counterpart_and_membership(self):
        person,org=[uid(),uid()];before=self.repo.one('SELECT count(*) n FROM people')['n']
        with self.assertRaises(ValueError):research.save_profile(self.repo,{'kind':'people','new_id':person,'fields':{'display_name':'Must roll back'},
            'related_records':[{'kind':'organizations','id':org,'fields':{'name':'Must roll back too'}}],
            'memberships':[{'id':uid(),'project_id':self.f.project,'role':'participant'}],
            'affiliations':[{'id':uid(),'organization_id':org,'role':'employee','starts_on':'2026-02-01','ends_on':'2025-01-01'}]})
        self.assertEqual(self.repo.one('SELECT count(*) n FROM people')['n'],before)
        self.assertIsNone(self.repo.one('SELECT * FROM organizations WHERE id=?',(org,)))
        self.assertIsNone(self.repo.one('SELECT * FROM people WHERE id=?',(person,)))
    def test_organization_profile_can_create_linked_person(self):
        person,org=[uid(),uid()]
        research.save_profile(self.repo,{'kind':'organizations','new_id':org,'fields':{'name':'Synthetic school','industry':'Education'},
            'related_records':[{'kind':'people','id':person,'fields':{'display_name':'Synthetic director','role':'guide'}}],
            'affiliations':[{'id':uid(),'person_id':person,'role':'employee','job_title':'Director'}],
            'memberships':[{'id':uid(),'project_id':self.f.project,'role':'research partner'}]})
        self.assertEqual(self.repo.one('SELECT * FROM affiliations WHERE organization_id=?',(org,))['person_id'],person)
        self.assertEqual(self.repo.one('SELECT role FROM people WHERE id=?',(person,))['role'],'guide')
    def test_membership_edit_preserves_legacy_role_stable_id_notes_and_attributes(self):
        member=self.membership();fid=self.field('cohort_detail','project_people')
        research.save_relationship(self.repo,{'kind':'project_people','fields':member|{'role':'guide','notes':'Updated note'},'research_values':[{'field_id':fid,'record_id':member['id'],'value':'Longitudinal'}]})
        saved=self.repo.one('SELECT * FROM project_people WHERE id=?',(member['id'],))
        self.assertEqual(saved['role'],'participant');self.assertEqual(saved['notes'],'Updated note')
        self.assertEqual(self.repo.one('SELECT value_json FROM research_values WHERE field_id=?',(fid,))['value_json'],'"Longitudinal"')
        self.assertEqual(self.repo.one('SELECT count(*) n FROM project_people WHERE person_id=?',(self.f.person,))['n'],1)
    def test_typed_values_and_invalid_value_rollback(self):
        definitions=[self.field('experience',typ='number'),self.field('date',typ='date'),self.field('group',typ='choice',options=['A','B']),self.field('interests',typ='multiple_choice',options=['Research','Teaching'])]
        values=[10.5,'2025-03-04','B',['Research','Teaching']]
        request=self.profile(research_values=[{'field_id':fid,'value':value} for fid,value in zip(definitions,values)])
        research.save_profile(self.repo,request)
        self.assertEqual(len(self.repo.rows('SELECT * FROM research_values')),4)
        for value in ['10',float('inf'),True]:
            with self.assertRaises(ValueError):research.save_profile(self.repo,self.profile(fields={'id':self.f.person,'display_name':'Must not change'},research_values=[{'field_id':definitions[0],'value':value}]))
        self.assertEqual(self.repo.one('SELECT display_name FROM people WHERE id=?',(self.f.person,))['display_name'],'Synthetic participant')
        with self.assertRaises(ValueError):research.save_profile(self.repo,self.profile(research_values=[{'field_id':definitions[3],'value':['Research','Research']}]))
    def test_fields_are_scoped_and_used_options_cannot_disappear(self):
        other=research.save_record(self.repo,'projects',{'name':'Other project'})['id'];fid=self.field('group',typ='choice',options=['A','B'])
        research.save_profile(self.repo,self.profile(research_values=[{'field_id':fid,'value':'A'}]))
        with self.assertRaises(ValueError):research.save_field(self.repo,{'id':fid,'project_id':self.f.project,'target_kind':'people','field_key':'group','label':'Changed label','data_type':'choice','options':['B']})
        second=self.field('other_value',project=other)
        with self.assertRaises(ValueError):research.save_profile(self.repo,self.profile(research_values=[{'field_id':second,'value':'Out of scope'}]))
        with self.assertRaises(ValueError):research.save_field(self.repo,{'id':fid,'project_id':self.f.project,'target_kind':'people','field_key':'renamed','label':'Label','data_type':'choice','options':['A','B']})
    def test_relationship_attribute_owner_validation(self):
        fid=self.field('work_context','affiliations');org=research.save_record(self.repo,'organizations',{'name':'Synthetic org'})['id']
        aff=research.save_record(self.repo,'affiliations',{'person_id':self.f.guide,'organization_id':org,'role':'employee'})['id']
        with self.assertRaises(ValueError):research.save_profile(self.repo,self.profile(research_values=[{'field_id':fid,'record_id':aff,'value':'Wrong person'}]))
    def test_duplicate_membership_and_retargeting_are_rejected_without_changes(self):
        member=self.membership()
        with self.assertRaises(ValueError):research.save_relationship(self.repo,{'kind':'project_people','new_id':uid(),'fields':{'project_id':self.f.project,'person_id':self.f.person,'role':member['role'],'cohort':'Should not overwrite'}})
        self.assertEqual(self.membership(),member)
        org=research.save_record(self.repo,'organizations',{'name':'First'})['id'];other=research.save_record(self.repo,'organizations',{'name':'Second'})['id']
        aff=research.save_record(self.repo,'affiliations',{'person_id':self.f.person,'organization_id':org,'role':'employee'})['id']
        row=self.repo.one('SELECT * FROM affiliations WHERE id=?',(aff,))
        with self.assertRaises(ValueError):research.save_relationship(self.repo,{'kind':'affiliations','fields':row|{'organization_id':other}})
        self.assertEqual(self.repo.one('SELECT organization_id FROM affiliations WHERE id=?',(aff,))['organization_id'],org)
    def test_research_updates_do_not_change_frozen_coding_requests(self):
        self.f.run();before=self.repo.rows('SELECT id,request_sha256,input_text_asset_id,complete_request_asset_id FROM tasks ORDER BY id')
        fid=self.field('background')
        research.save_profile(self.repo,self.profile(fields={'id':self.f.person,'display_name':'Renamed synthetic person','notes':'Research metadata only'},research_values=[{'field_id':fid,'value':'Must stay outside coding prompts'}]))
        self.assertEqual(self.repo.rows('SELECT id,request_sha256,input_text_asset_id,complete_request_asset_id FROM tasks ORDER BY id'),before)
        for task in before:self.assertNotIn(b'Must stay outside coding prompts',self.repo.read_asset(task['complete_request_asset_id']))

    def test_research_export_without_coding_and_snapshot_preservation(self):
        fid=self.field('experience',typ='number');choices=self.field('areas',typ='multiple_choice',options=['Research','Teaching'])
        research.save_profile(self.repo,self.profile(fields={'id':self.f.person,'display_name':'Synthetic participant','notes':'=KEEP_AS_TEXT'},research_values=[{'field_id':fid,'value':7.5},{'field_id':choices,'value':['Teaching','Research']}]))
        path=Path(self.temp.name)/'Research Export';out=exporting.export(self.repo,{'kind':'research','destination':str(path)})
        self.assertEqual(out['assessments'],0);self.assertTrue((path/'Research Records.xlsx').exists())
        rows=[json.loads(x) for x in (path/'ResearchValues.jsonl').read_text().splitlines()];self.assertEqual(len(rows),2)
        self.assertEqual(next(r for r in rows if r['research_field_id']==fid)['value_number'],7.5)
        self.assertEqual(len((path/'ResearchChoices.jsonl').read_text().splitlines()),2)
        original=(path/'People.jsonl').read_bytes()
        research.save_profile(self.repo,self.profile(fields={'id':self.f.person,'display_name':'Changed later'}))
        self.assertEqual((path/'People.jsonl').read_bytes(),original)
        import openpyxl
        book=openpyxl.load_workbook(path/'Research Records.xlsx');sheet=book['People'];headers=[x.value for x in sheet[1]];column=headers.index('notes')+1
        self.assertTrue(any(sheet.cell(i,column).value=='=KEEP_AS_TEXT' and sheet.cell(i,column).data_type=='s' for i in range(2,sheet.max_row+1)));book.close()
    def test_coding_export_adds_attributes_without_multiplying_assessments(self):
        f=self.f;run=f.run(manual=True)
        for task in self.repo.rows('SELECT * FROM tasks'):results.accept(self.repo,task['id'],f.response(task),origin='manual',author='test')
        results.select_first(self.repo,run['run_id'])
        org=research.save_record(self.repo,'organizations',{'name':'Synthetic org'})['id']
        for role in ['employee','advisor']:research.save_record(self.repo,'affiliations',{'person_id':f.person,'organization_id':org,'role':role})
        fid=self.field('experience',typ='number');research.save_profile(self.repo,self.profile(research_values=[{'field_id':fid,'value':12}]))
        contract,tables=exporting.collect(self.repo,{})
        self.assertEqual(contract['version'],'1.4');self.assertEqual(len(tables['Assessments']),4);self.assertEqual(len(tables['Assignments']),4);self.assertEqual(len(tables['Affiliations']),2);self.assertEqual(len(tables['ResearchValues']),1)
        second=research.save_record(self.repo,'projects',{'name':'Other'})['id'];self.field('private_to_other',project=second)
        _,scoped=exporting.collect_research(self.repo,f.project)
        self.assertEqual({r['project_id'] for r in scoped['ResearchFields']},{f.project})

class MigrationTests(unittest.TestCase):
    def test_existing_v1_library_is_backed_up_and_migrated_idempotently(self):
        base=ROOT/'Verification'/'Test Work';base.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as temp:
            root=Path(temp)/'Old.syntaxlibrary';root.mkdir();db=sqlite3.connect(root/'Research.sqlite')
            db.executescript((ROOT/'Engine/schema.sql').read_text())
            db.executescript('CREATE TABLE prepared_inputs(preparation_id TEXT NOT NULL REFERENCES preparations(id),block_id TEXT NOT NULL REFERENCES blocks(id),input_order INTEGER NOT NULL,input_asset_id TEXT NOT NULL REFERENCES assets(id),PRIMARY KEY(preparation_id,block_id)); CREATE TABLE settings(key TEXT PRIMARY KEY,value_json TEXT NOT NULL); CREATE TABLE import_receipts(id TEXT PRIMARY KEY,transcript_revision_id TEXT NOT NULL REFERENCES transcript_revisions(id),source_asset_id TEXT NOT NULL REFERENCES assets(id),source_path TEXT NOT NULL,created_at TEXT NOT NULL);')
            db.execute('INSERT INTO library VALUES (?,?,?)',(uid(),1,now()));project,person=uid(),uid()
            db.execute('INSERT INTO projects(id,project_code,name,created_at,updated_at) VALUES (?,?,?,?,?)',(project,'OLD','Preserved project',now(),now()))
            db.execute('INSERT INTO people(id,display_name,created_at,updated_at) VALUES (?,?,?,?)',(person,'Preserved person',now(),now()))
            db.execute('INSERT INTO project_people(project_id,person_id,project_person_code,role) VALUES (?,?,?,?)',(project,person,'OLD-P','participant'));db.commit();db.close()
            (root/'Library.json').write_text(canonical({'application':'Syntax','format_version':1,'library_id':sqlite3.connect(root/'Research.sqlite').execute('SELECT id FROM library').fetchone()[0]}))
            repo=Repository(root);identifier=repo.one('SELECT id FROM project_people')['id']
            self.assertTrue(identifier);self.assertEqual(repo.one('SELECT schema_version FROM library')['schema_version'],5)
            backups=list((root/'Backups').glob('Before-research-schema-2-*/Research.sqlite'));self.assertEqual(len(backups),1)
            old=sqlite3.connect(backups[0]);self.assertEqual(old.execute('SELECT schema_version FROM library').fetchone()[0],1);old.close();repo.close()
            repo=Repository(root);self.assertEqual(repo.one('SELECT id FROM project_people')['id'],identifier);repo.close()
