"""Single-writer SQLite and content-addressed assets. No dependency on Gloss."""
from pathlib import Path
from contextlib import contextmanager
import fcntl, json, shutil, sqlite3, os
from common import now,uid,digest,canonical,atomic,require
ROOT=Path(__file__).resolve().parent
class Repository:
    def __init__(self,library,lock=True):
        self.root=Path(library).expanduser().resolve();self.root.mkdir(parents=True,exist_ok=True)
        self.lock_file=(self.root/'.writer.lock').open('a+')
        if lock:
            try:fcntl.flock(self.lock_file,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                self.lock_file.close();raise ValueError('This Syntax library is already open in another process.')
        for p in ['Assets/sha256','Runs','Staging','Backups','Coding Work/empty']:(self.root/p).mkdir(parents=True,exist_ok=True)
        self._transaction_depth=0
        self.db=sqlite3.connect(self.root/'Research.sqlite');self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON');self.db.execute('PRAGMA journal_mode=WAL');self.db.execute('PRAGMA synchronous=FULL');self.db.execute('PRAGMA busy_timeout=5000')
        new_library=not self.db.execute("SELECT name FROM sqlite_master WHERE name='library'").fetchone()
        if new_library:
            self.db.executescript((ROOT/'schema.sql').read_text())
            self.db.executescript('''CREATE TABLE prepared_inputs(preparation_id TEXT NOT NULL REFERENCES preparations(id),block_id TEXT NOT NULL REFERENCES blocks(id),input_order INTEGER NOT NULL,input_asset_id TEXT NOT NULL REFERENCES assets(id),PRIMARY KEY(preparation_id,block_id));
            CREATE TABLE settings(key TEXT PRIMARY KEY,value_json TEXT NOT NULL);
            CREATE TABLE import_receipts(id TEXT PRIMARY KEY,transcript_revision_id TEXT NOT NULL REFERENCES transcript_revisions(id),source_asset_id TEXT NOT NULL REFERENCES assets(id),source_path TEXT NOT NULL,created_at TEXT NOT NULL);''')
            self.insert('library',id=uid(),schema_version=1,created_at=now())
            for n in ['Coaching','Interview','Follow-up','Other']:self.insert('session_types',id=uid(),name=n)
            self.db.commit()
            atomic(self.root/'Library.json',canonical({'application':'Syntax','format_version':1,'library_id':self.one('SELECT id FROM library')['id']}))
        version=self.one('SELECT schema_version FROM library')['schema_version']
        require(version in (1,2,3,4,5),'This library was created by an incompatible Syntax version.')
        if version==1:
            if not new_library:self.backup(self.root/'Backups'/('Before-research-schema-2-'+now().replace(':','-')))
            # executescript is atomic here; the backup is complete before migration.
            migration=(ROOT/'research_schema.sql').read_text()
            try:
                self.db.executescript('BEGIN IMMEDIATE;\n'+migration+'\nUPDATE project_people SET id=lower(hex(randomblob(16))) WHERE id IS NULL;\nUPDATE library SET schema_version=2;\nCOMMIT;')
            except BaseException:
                self.db.rollback();raise
        # Additive handoff fields preserve existing version-2 libraries and older readers.
        if 'session_number' not in {r['name'] for r in self.rows('PRAGMA table_info(sessions)')}:
            if not new_library:self.backup(self.root/'Backups'/('Before-transcript-handoff-'+now().replace(':','-')))
            self.db.execute('ALTER TABLE sessions ADD COLUMN session_number TEXT')
        self.db.execute('CREATE TABLE IF NOT EXISTS transcript_source_links(namespace TEXT NOT NULL,external_id TEXT NOT NULL,transcript_id TEXT NOT NULL REFERENCES transcripts(id),PRIMARY KEY(namespace,external_id))')
        if self.one('SELECT schema_version FROM library')['schema_version']==2:
            if not new_library:self.backup(self.root/'Backups'/('Before-authoring-schema-3-'+now().replace(':','-')))
            migration=(ROOT/'authoring_schema.sql').read_text()
            try:self.db.executescript('BEGIN IMMEDIATE;\n'+migration+'\nUPDATE library SET schema_version=3;\nCOMMIT;')
            except BaseException:self.db.rollback();raise
            for dimension in self.rows('SELECT * FROM dimensions WHERE draft_json IS NOT NULL'):
                self.insert('codebook_drafts',id=uid(),dimension_id=dimension['id'],title=dimension['name'],request_json=dimension['draft_json'],revision=1,created_at=now(),updated_at=now())
            self.db.commit()
        # Frozen records may only be inserted, never revised in place. Research metadata
        # and explicit selection/status tables remain editable through their services.
        for table in ['assets','transcript_revisions','speakers','passages','preparations','blocks','block_sources','sentences','prepared_inputs','codebook_versions','codes','prompt_versions','configurations','configuration_preset_versions','experiment_condition_configurations','run_targets','assessments','assignments','assignment_sentences']:
            for operation in ['UPDATE','DELETE']:
                self.db.execute(f"CREATE TRIGGER IF NOT EXISTS immutable_{table}_{operation.lower()} BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT,'Frozen records are immutable; create a new revision.'); END")
        self.db.execute("CREATE TRIGGER IF NOT EXISTS immutable_task_request BEFORE UPDATE OF run_target_id,block_id,input_order,input_text_asset_id,complete_request_asset_id,request_sha256 ON tasks BEGIN SELECT RAISE(ABORT,'Frozen request identities cannot change.'); END")
        self.db.commit()
        require(self.one('SELECT schema_version FROM library')['schema_version']in (3,4,5),'This library was created by an incompatible Syntax version.')
        import pricing
        pricing.install(self)
        import sync_identity
        self.device=sync_identity.identity(self)
        if self.one('SELECT schema_version FROM library')['schema_version']==3:
            if not new_library:self.backup(self.root/'Backups'/('Before-cloud-schema-4-'+now().replace(':','-')))
            migration=(ROOT/'cloud_schema.sql').read_text()
            self.db.executescript('BEGIN IMMEDIATE;\n'+migration+'\nUPDATE library SET schema_version=4;\nCOMMIT;')
            for run in self.rows('SELECT id FROM runs'):
                self.db.execute('INSERT OR IGNORE INTO run_ownership VALUES (?,?,?)',(run['id'],self.device['id'],self.device['name']))
            self.db.commit()
        if self.one('SELECT schema_version FROM library')['schema_version']==4:
            if not new_library:self.backup(self.root/'Backups'/('Before-person-role-schema-5-'+now().replace(':','-')))
            migration=(ROOT/'person_role_schema.sql').read_text()
            try:self.db.executescript('BEGIN IMMEDIATE;\n'+migration+'\nUPDATE library SET schema_version=5;\nCOMMIT;')
            except BaseException:self.db.rollback();raise
        for operation in ['UPDATE','DELETE']:
            self.db.execute(f"CREATE TRIGGER IF NOT EXISTS immutable_run_ownership_{operation.lower()} BEFORE {operation} ON run_ownership BEGIN SELECT RAISE(ABORT,'A run stays on its originating Mac.'); END")
        self.db.commit()
        from library_sync import recover_files
        recover_files(self)
    def rows(self,sql,args=()):return [dict(r) for r in self.db.execute(sql,args).fetchall()]
    def one(self,sql,args=()):
        r=self.db.execute(sql,args).fetchone();return dict(r) if r else None
    def insert(self,table,**row):
        self.db.execute(f'INSERT INTO {table} ({",".join(row)}) VALUES ({",".join("?" for _ in row)})',tuple(row.values()))
        if table=='runs':self.db.execute('INSERT INTO run_ownership VALUES (?,?,?)',(row['id'],self.device['id'],self.device['name']))
        return row.get('id')
    def asset(self,data,media_type='text/plain'):
        data=data.encode('utf-8') if isinstance(data,str) else data;h=digest(data);relative=f'Assets/sha256/{h[:2]}/{h}';path=self.root/relative
        if path.exists():require(digest(path.read_bytes())==h,'A saved asset has changed: '+h)
        else:atomic(path,data)
        self.db.execute('INSERT OR IGNORE INTO assets VALUES (?,?,?,?,?,?)',(h,h,relative,len(data),media_type,now()));return h
    def read_asset(self,id):
        r=self.one('SELECT * FROM assets WHERE id=?',(id,));require(r,'Missing asset record.')
        data=(self.root/r['relative_path']).read_bytes();require(digest(data)==r['sha256'],'A saved file failed its integrity check.');return data
    @contextmanager
    def transaction(self):
        depth=self._transaction_depth
        name='mutation_'+str(depth)
        self.db.execute('SAVEPOINT '+name);self._transaction_depth+=1
        try:
            yield
            self.db.execute('RELEASE '+name)
            if depth==0:self.db.commit()
        except BaseException:
            self.db.execute('ROLLBACK TO '+name);self.db.execute('RELEASE '+name)
            if depth==0:self.db.rollback()
            raise
        finally:self._transaction_depth=depth
    def event(self,kind,run_id=None,attempt_id=None,**payload):
        self.insert('events',run_id=run_id,attempt_id=attempt_id,kind=kind,occurred_at=now(),payload_json=canonical(payload));self.db.commit()
    def setting(self,key,default=None):
        row=self.one('SELECT value_json FROM settings WHERE key=?',(key,));return json.loads(row['value_json']) if row else default
    def set_setting(self,key,value):
        self.db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',(key,canonical(value)));self.db.commit()
    def verify(self):
        errors=[]
        if self.one('PRAGMA integrity_check')['integrity_check']!='ok':errors.append('SQLite integrity check failed')
        if self.rows('PRAGMA foreign_key_check'):errors.append('Unresolved database references')
        for asset in self.rows('SELECT * FROM assets'):
            p=self.root/asset['relative_path']
            if not p.is_file() or digest(p.read_bytes())!=asset['sha256']:errors.append('Missing/changed asset '+asset['id'])
        for s in self.rows('SELECT s.*,b.full_text block_text FROM sentences s JOIN blocks b ON b.id=s.block_id'):
            if s['block_text'][s['start_character']:s['end_character']]!=s['full_text']:errors.append('Invalid sentence span '+s['id'])
        return {'ok':not errors,'errors':errors,'assets':self.one('SELECT count(*) n FROM assets')['n']}
    def backup(self,destination=None):
        from library_storage import backup
        return backup(self,destination,kind='migration' if destination and Path(destination).name.startswith('Before-') else 'manual')
    def close(self):
        self.db.close();self.lock_file.close()
