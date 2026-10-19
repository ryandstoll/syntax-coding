"""Person role migration, historical isolation, export and replication. Fictional data only."""
import json,sqlite3,tempfile,unittest,sys,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'Engine'),str(ROOT/'Tests/EngineTests')]
from test_pipeline import Fixture
from repository import Repository
from common import uid,canonical,atomic,digest
import research,exporting,library_storage,library_sync as sync

class PersonRoleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.f=Fixture(self.temp.name);self.r=self.f.repo
    def tearDown(self):self.f.close();self.temp.cleanup()
    def test_roles_without_project_and_strict_validation(self):
        for role in ['participant','guide']:
            p=research.save_record(self.r,'people',{'display_name':'Independent '+role,'role':role})['id']
            self.assertEqual(self.r.one('SELECT role FROM people WHERE id=?',(p,))['role'],role)
            self.assertFalse(self.r.one('SELECT * FROM project_people WHERE person_id=?',(p,)))
        before=self.r.rows('SELECT * FROM people')
        for value in ['researcher','Guide','',None,True]:
            with self.assertRaises(ValueError):research.set_person_role(self.r,{'id':self.f.person,'role':value})
            with self.assertRaises(ValueError):research.save_record(self.r,'people',{'display_name':'Invalid','role':value})
        self.assertEqual(self.r.rows('SELECT * FROM people'),before)
    def test_role_change_does_not_rewrite_history_or_frozen_requests(self):
        self.f.run();tables=['session_people','project_people','speakers','blocks','tasks','task_context']
        before={t:self.r.rows('SELECT * FROM '+t) for t in tables}
        research.set_person_role(self.r,{'id':self.f.person,'role':'guide'})
        for t,rows in before.items():self.assertEqual(self.r.rows('SELECT * FROM '+t),rows,t)
        project=research.save_record(self.r,'projects',{'name':'Second study'})['id']
        link=research.save_membership(self.r,'project_people',{'project_id':project,'person_id':self.f.person,'role':'ignored free text'})
        self.assertEqual(self.r.one('SELECT role FROM project_people WHERE id=?',(link['id'],))['role'],'guide')
    def test_role_is_exported_and_backup_restores_exact_profile(self):
        research.set_person_role(self.r,{'id':self.f.person,'role':'guide'})
        out=Path(self.temp.name)/'Export';exporting.export(self.r,{'kind':'research','destination':str(out)})
        rows=[json.loads(x) for x in (out/'People.jsonl').read_text().splitlines()]
        self.assertEqual(next(p for p in rows if p['person_id']==self.f.person)['role'],'guide')
        import openpyxl
        book=openpyxl.load_workbook(out/'Research Records.xlsx');headers=[x.value for x in book['People'][1]];self.assertIn('role',headers);book.close()
        backup=self.r.backup();restored=library_storage.restore(backup['path'],Path(self.temp.name)/'Restored.syntaxlibrary');other=Repository(restored['path'])
        try:self.assertEqual(other.one('SELECT role FROM people WHERE id=?',(self.f.person,))['role'],'guide')
        finally:other.close()
    def test_v4_migration_backfills_only_unambiguous_and_retains_history(self):
        root=self.r.root
        unknown=research.save_record(self.r,'people',{'display_name':'Unknown'})['id']
        mixed=research.save_record(self.r,'people',{'display_name':'Mixed'})['id']
        # Existing mixed project roles must be retained without inventing a global role.
        self.r.db.execute('INSERT INTO project_people(project_id,person_id,role,project_person_code) VALUES (?,?,?,?)',(self.f.project,mixed,'participant','M'))
        self.r.db.execute('INSERT INTO project_people(project_id,person_id,role,project_person_code) VALUES (?,?,?,?)',(self.f.project,mixed,'guide','M'))
        self.r.db.commit();history={t:self.r.rows('SELECT * FROM '+t) for t in ['project_people','session_people','speakers','blocks','sentences']}
        self.r.close();db=sqlite3.connect(root/'Research.sqlite');db.execute('ALTER TABLE people DROP COLUMN role');db.execute('UPDATE library SET schema_version=4');db.commit();db.close()
        self.r=Repository(root);self.f.repo=self.r
        self.assertEqual(self.r.one('SELECT schema_version FROM library')['schema_version'],5)
        roles={p['id']:p['role'] for p in self.r.rows('SELECT * FROM people')}
        self.assertEqual(roles[self.f.person],'participant');self.assertEqual(roles[self.f.guide],'guide')
        self.assertIsNone(roles[unknown]);self.assertIsNone(roles[mixed])
        for t,rows in history.items():self.assertEqual(self.r.rows('SELECT * FROM '+t),rows)
        backup=list((root/'Backups').glob('Before-person-role-schema-5-*'));self.assertEqual(len(backup),1);self.assertTrue(library_storage.verify(backup[0],True)['ok'])
        self.r.close();self.r=Repository(root);self.f.repo=self.r
        self.assertEqual(len(list((root/'Backups').glob('Before-person-role-schema-5-*'))),1)

class PersonRoleSyncTests(unittest.TestCase):
    def test_legacy_packet_and_role_edit_merge_without_rewriting_packet(self):
        with tempfile.TemporaryDirectory() as temp:
            a=Repository(Path(temp)/'A');b=Repository(Path(temp)/'B')
            try:
                person=research.save_record(a,'people',{'display_name':'Legacy person'})['id'];sync.enable(a);sync.enable(b,sync.status(a)['workspace'])
                outgoing=sync.pending(a)['packets'][0];packet=json.loads(Path(outgoing['path']).read_text());packet['schema']=4
                for op in packet['operations']:
                    if op['table']=='people':op['value'].pop('role')
                raw=canonical(packet);path=sync.directory(b)/'Incoming-v4.json';atomic(path,raw)
                for chunk in outgoing['blobs']:atomic(sync.directory(b)/'Blobs'/chunk['id'],Path(chunk['path']).read_bytes())
                sync.receive(b,path);self.assertFalse(sync.status(b)['failures']);self.assertIsNone(b.one('SELECT role FROM people')['role'])
                self.assertEqual((sync.directory(b)/'Packets'/(digest(raw)+'.json')).read_text(),raw)
                broot=b.root;b.close();db=sqlite3.connect(broot/'Research.sqlite');db.execute('ALTER TABLE people DROP COLUMN role');db.execute('UPDATE library SET schema_version=4');db.commit();db.close();b=Repository(broot)
                self.assertEqual((sync.directory(b)/'Packets'/(digest(raw)+'.json')).read_text(),raw)
                research.set_person_role(b,{'id':person,'role':'guide'});sync.capture(b)
                legacy_op=next(op for op in packet['operations'] if op['table']=='people')
                newer=dict(legacy_op,id=uid(),parents=[legacy_op['id']],value=dict(legacy_op['value'],display_name='Legacy name edit'))
                packet.update(parents=[digest(raw)],operations=[newer],files=[]);incoming=sync.directory(b)/'Incoming-v4-name.json';atomic(incoming,canonical(packet));sync.receive(b,incoming)
                saved=b.one('SELECT * FROM people');self.assertEqual(saved['role'],'guide');self.assertEqual(saved['display_name'],'Legacy name edit');self.assertFalse(sync.status(b)['conflicts'])
                self.assertTrue(library_storage.verify(b.root)['ok'])
            finally:a.close();b.close()
