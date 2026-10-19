"""Prepared-folder interoperability and immutable preparation revision tests."""
import json,sys,tempfile,unittest
from pathlib import Path
from test_pipeline import Fixture,ROOT
sys.path.insert(0,str(ROOT/'Engine'))
import importing
from common import canonical,atomic,digest
class PreparedTests(unittest.TestCase):
    def setUp(self):
        base=ROOT/'Verification'/'Test Work';base.mkdir(parents=True,exist_ok=True);self.temp=tempfile.TemporaryDirectory(dir=base);self.f=Fixture(self.temp.name);self.folder=Path(self.temp.name)/'Prepared';self.folder.mkdir();self.make()
    def tearDown(self):self.f.close();self.temp.cleanup()
    def make(self,merged=False):
        import openpyxl
        repo=self.f.repo;prep=self.f.imported['preparation_id'];tid='PREPARED_FIXTURE';blocks=[];sentences=[]
        for i,b in enumerate(repo.rows('SELECT b.*,s.source_speaker_id,s.role FROM blocks b JOIN speakers s ON s.id=b.speaker_id WHERE b.preparation_id=? ORDER BY sequence',(prep,)),1):
            block={'transcript_id':tid,'block_id':b['block_label'],'sequence':i,'speaker_id':b['source_speaker_id'],'role':'Participant' if b['role']=='participant' else 'Interviewer','timestamp':'','full_text':b['full_text'],'preceding_block_id':f'B{i-1:03d}' if i>1 else '','source_file':'Synthetic prepared source.txt'};blocks.append(block)
            if b['role']=='participant':
                ss=repo.rows('SELECT * FROM sentences WHERE block_id=? ORDER BY sequence',(b['id'],))
                if merged:ss=[{'sentence_label':'S001','sequence':1,'full_text':b['full_text'],'start_character':0,'end_character':len(b['full_text'])}]
                for s in ss:sentences.append({'transcript_id':tid,'block_id':b['block_label'],'sentence_id':s['sentence_label'],'sentence_sequence':s['sequence'],'sentence_text':s['full_text'],'start_character':s['start_character'],'end_character':s['end_character']})
        inputs=[]
        for b in blocks:
            if b['role']!='Participant':continue
            ss=[s for s in sentences if s['block_id']==b['block_id']];prev=blocks[b['sequence']-2]
            inputs.append({'transcript_id':tid,'focal_block_id':b['block_id'],'preceding_block':prev,'focal_block':b,'focal_sentences':ss,'input_text':importing.input_text(prev,b,ss)})
        book=openpyxl.Workbook();book.remove(book.active)
        for name,headers,keys,rows in [('Response Blocks',importing.BLOCK_HEADERS,importing.BLOCK_KEYS,blocks),('Sentences',importing.SENT_HEADERS,importing.SENT_KEYS,sentences)]:
            ws=book.create_sheet(name);ws.append(headers)
            for row in rows:
                ws.append([row[k] for k in keys])
                for cell in ws[ws.max_row]:
                    if isinstance(cell.value,str):cell.data_type='s';cell.number_format='@'
            ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
        book.save(self.folder/'Prepared Transcript.xlsx');book.close()
        atomic(self.folder/'Coding Inputs.jsonl',''.join(canonical(r)+'\n' for r in inputs));(self.folder/'Individual Inputs').mkdir(exist_ok=True)
        for i,r in enumerate(inputs,1):atomic(self.folder/'Individual Inputs'/f'{i:03d}_{r["focal_block_id"]}.txt',r['input_text'])
        files=['Prepared Transcript.xlsx','Coding Inputs.jsonl']+['Individual Inputs/'+f.name for f in sorted((self.folder/'Individual Inputs').glob('*.txt'))]
        manifest={'transcript_id':tid,'source_filename':'Synthetic prepared source.txt','source_sha256':'c'*64,'counts':{'total_blocks':len(blocks),'participant_blocks':4,'sentences':len(sentences),'coding_inputs':4},'speaker_mapping':{'G':{'speaker_id':'G','source_label':'Guide'},'P':{'speaker_id':'P','source_label':'Participant'}},'preprocessing_script':{'version':'synthetic-1','sha256':'d'*64},'sentence_segmentation_configuration':{'synthetic_fixture':True},'validation':{'status':'PASS','checks':{k:'PASS' for k in ['all_source_characters_accounted_for','responses_exactly_match_source_slices','sentence_text_exactly_equals_original_slice','sentence_concatenation_exactly_reconstructs_response','exactly_one_input_per_participant_in_source_order','input_bundle_exact_expected_content']}},'unresolved_problems':[],'output_sha256':{f:digest((self.folder/f).read_bytes()) for f in files}}
        atomic(self.folder/'Preparation Manifest.json',canonical(manifest));atomic(self.folder/'Unrelated.txt','This file must be ignored.')
    def request(self):return self.f.request|{'path':str(self.folder),'existing_transcript_id':None}
    def test_prepared_import_keeps_exact_input_bytes(self):
        result=importing.import_transcript(self.f.repo,self.request());row=self.f.repo.one('SELECT * FROM prepared_inputs WHERE preparation_id=? ORDER BY input_order',(result['preparation_id'],));self.assertEqual(self.f.repo.read_asset(row['input_asset_id']),(self.folder/'Individual Inputs/001_B002.txt').read_bytes())
        again=importing.import_transcript(self.f.repo,self.request());self.assertTrue(again['reused']);self.assertEqual(again['preparation_id'],result['preparation_id'])
    def test_segmentation_changes_preparation_not_source_revision(self):
        first=importing.import_transcript(self.f.repo,self.request());before=self.f.repo.one('SELECT transcript_revision_id FROM preparations WHERE id=?',(first['preparation_id'],))
        self.make(merged=True);second=importing.import_transcript(self.f.repo,self.request());after=self.f.repo.one('SELECT transcript_revision_id FROM preparations WHERE id=?',(second['preparation_id'],))
        self.assertEqual(first['transcript_id'],second['transcript_id']);self.assertEqual(before,after);self.assertNotEqual(first['preparation_id'],second['preparation_id'])
    def test_required_hash_mismatch_blocks_import(self):
        with (self.folder/'Coding Inputs.jsonl').open('a') as f:f.write('{}\n')
        with self.assertRaises(ValueError):importing.prepared(self.folder)
    def test_numeric_file_order_is_checked(self):
        original=self.folder/'Individual Inputs/001_B002.txt';original.rename(original.with_name('099_B002.txt'))
        with self.assertRaises(ValueError):importing.prepared(self.folder)
