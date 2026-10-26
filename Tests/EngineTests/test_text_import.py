"""Fictional text fixtures; no participant transcripts are stored in the repository."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Engine'))
import text_import,importing,research,library_storage
from repository import Repository
from common import digest

class TextParserTests(unittest.TestCase):
    def parse(self,text,opts=None):
        raw=text.encode('utf8');result=text_import.parse(Path('Fictional transcript.txt'),raw,opts)
        self.assertEqual(result['raw'],raw)
        for turn in result['passages']:
            self.assertEqual(turn['text'],text[turn['source_start_character']:turn['source_end_character']])
        return result

    def test_uppercase_acknowledgment_stays_in_timestamped_turn(self):
        r=self.parse('INTERVIEWER (09:27)\nOK.\n\nALEX (09:27)\nI chose a next step.\n')
        self.assertEqual([s['id'] for s in r['speakers']],['INTERVIEWER','ALEX'])
        self.assertEqual([p['text'] for p in r['passages']],['OK.','I chose a next step.'])

    def test_known_speaker_name_inside_timestamped_speech_is_not_a_heading(self):
        r=self.parse('Morgan (00:00)\nI wrote\nAlex\non the note.\nAlex (00:01)\nThanks.\n')
        self.assertEqual(len(r['passages']),2)
        self.assertEqual(r['passages'][0]['text'],'I wrote\nAlex\non the note.')

    def test_indented_header_and_no_required_blank_after_header(self):
        r=self.parse('  ---  \nparticipant: Alex\nrole tenure: Unknown\n\t--- \nAlex (00:00)\nHello.\n')
        self.assertEqual(r['metadata'],{'participant':'Alex','role tenure':'Unknown'})
        self.assertEqual(r['passages'][0]['source_line'],5)

    def test_no_blank_line_between_turns(self):
        r=self.parse('Guide (00:00)\nQuestion?\nAlex (00:01)\nResponse.\n')
        self.assertEqual([p['text'] for p in r['passages']],['Question?','Response.'])

    def test_crlf_unicode_and_extra_response_whitespace_preserved(self):
        r=self.parse('Guide (00:00)\r\nQuestion?  \r\n\r\n\r\nAlex (00:01)\r\nCafe\u0301 🧭.  \r\nNext line.\r\n')
        self.assertEqual(r['passages'][0]['text'],'Question?  \r\n')
        self.assertEqual(r['passages'][1]['text'],'Cafe\u0301 🧭.  \r\nNext line.')

    def test_inline_labels_and_continuation(self):
        r=self.parse('Morgan: What happened?\nAlex: I tried.\nI tried again.\n')
        self.assertEqual([p['speaker'] for p in r['passages']],['Morgan','Alex'])
        self.assertEqual(r['passages'][1]['text'],'I tried.\nI tried again.')

    def test_explicit_inline_labels_keep_other_colon_lines_as_speech(self):
        r=self.parse('Morgan: What happened?\nAlex: I made a list.\nNote: fictional example.\n',{'format':'inline','speaker_labels':['Morgan','Alex']})
        self.assertEqual(len(r['passages']),2)
        self.assertIn('Note: fictional example.',r['passages'][1]['text'])

    def test_bare_names_need_explicit_labels_not_uppercase_guess(self):
        with self.assertRaisesRegex(ValueError,'speaker labels'):
            self.parse('MORGAN\nQuestion?\nALEX\nSTOP\nI paused.\n')
        r=self.parse('MORGAN\nQuestion?\nALEX\nSTOP\nI paused.\n',{'format':'standalone','speaker_labels':['MORGAN','ALEX']})
        self.assertEqual(r['passages'][1]['text'],'STOP\nI paused.')

    def test_bare_role_labels_detected(self):
        r=self.parse('Guide\nQuestion?\nParticipant\nResponse.\n')
        self.assertEqual(len(r['passages']),2)

    def test_bracket_timestamps_and_timestamp_inline(self):
        r=self.parse('[0:01] Morgan\nQuestion?\nAlex [0:02]: A reply.\n[0:03] Morgan: Thanks.\n')
        self.assertEqual([p['speaker'] for p in r['passages']],['Morgan','Alex','Morgan'])
        self.assertEqual([p['text'] for p in r['passages']],['Question?','A reply.','Thanks.'])

    def test_bom_on_first_inline_heading(self):
        r=self.parse('\ufeffAlex: Exact words.\nMorgan: Thanks.\n')
        self.assertEqual(r['passages'][0]['text'],'Exact words.')

    def test_existing_research_format_body_matches_legacy_separator(self):
        r=self.parse('INTERVIEWER (00:00)\nA question.\n\nPARTICIPANT (00:01)\nA response.  \n')
        self.assertEqual([p['text'] for p in r['passages']],['A question.','A response.  '])

    def test_bad_header_has_filename_line_excerpt_and_action(self):
        with self.assertRaises(ValueError) as error:
            self.parse('---\nparticipant Alex\n---\nGuide (00:00)\nQuestion?\n')
        message=str(error.exception)
        for part in ['Fictional transcript.txt','line 2','participant Alex','field: value']:self.assertIn(part,message)

    def test_preamble_not_discarded(self):
        with self.assertRaisesRegex(ValueError,'line 1.*before the first'):
            self.parse('An unexplained introduction\nMorgan (00:00)\nHello.\n')

    def test_empty_turn_and_invalid_timestamp_are_actionable(self):
        with self.assertRaisesRegex(ValueError,'line 1.*no speech'):
            self.parse('Morgan (00:00)\nAlex (00:01)\nResponse.\n')
        with self.assertRaisesRegex(ValueError,'line 1.*timestamp'):
            self.parse('Morgan (00:99)\nHello.\n')

    def test_utf8_and_options_errors_are_explicit(self):
        with self.assertRaisesRegex(ValueError,'Fictional.txt.*line 1.*UTF-8'):
            text_import.parse(Path('Fictional.txt'),b'\xff')
        with self.assertRaisesRegex(ValueError,'unique'):
            self.parse('Guide\nHello.\n',{'speaker_labels':['Guide','Guide']})
        with self.assertRaisesRegex(ValueError,'not found'):
            self.parse('Guide (00:00)\nHello.\n',{'speaker_labels':['Guide','Alex']})

class TextImportIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='syntax-text-tests-');self.root=Path(self.temp.name)
        self.repo=Repository(self.root/'Workspace.syntaxlibrary')
        self.project=research.save_record(self.repo,'projects',{'name':'Fictional study'})['id']
        self.person=research.save_record(self.repo,'people',{'display_name':'Alex','role':'participant'})['id']
        self.path=self.root/'Fictional.txt'
        self.path.write_bytes(b'  ---\nparticipant: Alex\n---\nGuide (00:00)\nOK.\n\nAlex (00:01)\nI chose a step.\n')
    def tearDown(self):self.repo.close();self.temp.cleanup()
    def request(self):
        preview=importing.preview(self.repo,self.path)
        return {'path':str(self.path),'project_id':self.project,'confirmed_content':True,'preview_sha256':preview['preview_sha256'],'speakers':{'Guide':{'role':'guide'},'Alex':{'role':'participant','person_id':self.person}}}
    def test_preview_then_prepare_preserves_source_and_records_adapter_spans(self):
        raw=self.path.read_bytes();request=self.request();result=importing.import_transcript(self.repo,request)
        revision=self.repo.one('SELECT * FROM transcript_revisions')
        self.assertEqual((revision['import_adapter'],revision['adapter_version']),('research-text-v2','2.0'))
        self.assertEqual(self.repo.read_asset(revision['source_asset_id']),raw)
        preparation=self.repo.one('SELECT * FROM preparations WHERE id=?',(result['preparation_id'],))
        manifest=json.loads(self.repo.read_asset(preparation['manifest_asset_id']))
        self.assertEqual(manifest['text_import']['source_sha256'],digest(raw))
        self.assertEqual([b['full_text'] for b in self.repo.rows('SELECT * FROM blocks ORDER BY sequence')],['OK.','I chose a step.'])
        self.assertTrue(library_storage.verify(self.repo.root)['ok'])
        self.assertEqual(self.path.read_bytes(),raw)
    def test_changed_file_after_preview_rejected_before_writes(self):
        request=self.request();self.path.write_text(self.path.read_text().replace('a step','another step'))
        with self.assertRaisesRegex(ValueError,'changed after preview'):importing.import_transcript(self.repo,request)
        self.assertEqual(self.repo.one('SELECT count(*) n FROM transcripts')['n'],0)
    def test_changed_parse_after_preview_rejected(self):
        request=self.request();request['text_options']={'format':'standalone','speaker_labels':['Guide','Alex']}
        with self.assertRaisesRegex(ValueError,'changed after preview'):importing.import_transcript(self.repo,request)
        self.assertEqual(self.repo.one('SELECT count(*) n FROM transcripts')['n'],0)
    def test_file_failure_does_not_prevent_next_independent_import(self):
        bad=self.root/'Bad.txt';bad.write_text('Unlabeled speech.\n')
        with self.assertRaisesRegex(ValueError,'Bad.txt'):importing.preview(self.repo,bad)
        result=importing.import_transcript(self.repo,self.request())
        self.assertEqual(result['focal_responses'],1)

if __name__=='__main__':unittest.main()
