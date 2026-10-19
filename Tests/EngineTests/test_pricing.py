"""Public-price arithmetic and persistence, without any model requests."""
import json,sys,tempfile,unittest,sqlite3
from pathlib import Path
from decimal import Decimal
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'Engine'))
import pricing,exporting
from common import uid,now,canonical,atomic
from test_pipeline import Fixture

class PricingMathTests(unittest.TestCase):
    def setUp(self):self.rates={r['id']:r for r in pricing.parse((ROOT/'Engine/pricing_source.md').read_bytes())};self.sol=self.rates['gpt-6.1-sol']
    def usage(self,**changes):return {'input_tokens':1000000,'cached_input_tokens':200000,'cache_write_input_tokens':100000,'output_tokens':10000,'reasoning_tokens':9000}|changes
    def test_source_parser_and_exact_identifier(self):
        self.assertEqual(self.sol['short'],{'input':'2.00','cached':'0.10','write':'2.50','output':'10.00'})
        self.assertIn('gpt-5.5',self.rates);self.assertNotIn('gpt-5.5 (<272K context length)',self.rates)
        self.assertIsNone(pricing.quote(self.usage(),None)['low'])
    def test_categories_partition_input_reasoning_not_added(self):
        u=self.usage(input_tokens=100000,cached_input_tokens=20000,cache_write_input_tokens=10000)
        q=pricing.quote(u,self.sol)
        self.assertEqual(Decimal(q['low']),Decimal('.267'));self.assertEqual(q['low'],q['high'])
        self.assertEqual(q,pricing.quote(u|{'reasoning_tokens':0},self.sol))
    def test_context_threshold_per_request_and_whole_request(self):
        u=self.usage(input_tokens=272000,cached_input_tokens=0,cache_write_input_tokens=0,output_tokens=0)
        self.assertEqual(Decimal(pricing.quote(u,self.sol)['low']),Decimal('.544'))
        self.assertEqual(Decimal(pricing.quote(u|{'input_tokens':272001},self.sol)['low']),Decimal('1.088004'))
        self.assertEqual(sum(Decimal(pricing.quote(u,self.sol)['low']) for _ in range(4)),Decimal('2.176'))
    def test_missing_categories_are_bounds_and_unreported_totals_unavailable(self):
        q=pricing.quote(self.usage(input_tokens=100000,cached_input_tokens=20000,cache_write_input_tokens=None),self.sol)
        self.assertEqual(Decimal(q['low']),Decimal('.262'));self.assertEqual(Decimal(q['high']),Decimal('.302'))
        q=pricing.quote(self.usage(input_tokens=100000,cached_input_tokens=None,cache_write_input_tokens=None),self.sol)
        self.assertEqual(Decimal(q['low']),Decimal('.11'));self.assertEqual(Decimal(q['high']),Decimal('.35'))
        for key in ['input_tokens','output_tokens']:self.assertIsNone(pricing.quote(self.usage(**{key:None}),self.sol)['low'])
        self.assertEqual(pricing.quote(self.usage(input_tokens=0,output_tokens=0,cached_input_tokens=0,cache_write_input_tokens=0),self.sol)['low'],'0.00')
    def test_invalid_measurements_and_no_long_rate(self):
        for u in [self.usage(input_tokens=-1),self.usage(cached_input_tokens=1000001),self.usage(cache_write_input_tokens=True),self.usage(output_tokens=1.1)]:self.assertIsNone(pricing.quote(u,self.sol)['low'])
        self.assertIsNone(pricing.quote(self.usage(),self.rates['gpt-4o'])['low'])
    def test_parser_fails_closed(self):
        raw=(ROOT/'Engine/pricing_source.md').read_bytes()
        for bad in [b'<html>Oops</html>',raw.replace(b'Standard pricing data',b'New pricing data'),raw.replace(b'$2.00',b'USD 2.00'),raw.replace(b'272K input tokens.',b'300K input tokens.')]:
            with self.assertRaises(ValueError):pricing.parse(bad)

class PricingPersistenceTests(unittest.TestCase):
    def setUp(self):
        base=ROOT/'Verification/Test Work';base.mkdir(parents=True,exist_ok=True);self.temp=tempfile.TemporaryDirectory(dir=base);self.f=Fixture(self.temp.name);self.r=self.f.repo
    def tearDown(self):self.f.close();self.temp.cleanup()
    def attempt(self,rid,kind='participant',number=1,usage=None):
        task=self.r.one('SELECT t.id FROM tasks t JOIN run_targets rt ON rt.id=t.run_target_id WHERE rt.run_id=? ORDER BY t.input_order',(rid,))
        aid=uid();stamp=now();usage=usage if usage is not None else {'input_tokens':10000,'cached_input_tokens':2000,'cache_write_input_tokens':1000,'output_tokens':100,'reasoning_output_tokens':80}
        with self.r.transaction():
            self.r.insert('attempts',id=aid,run_id=rid,task_id=task['id'] if kind=='participant' else None,kind=kind,smoke_key=None if kind=='participant' else 'SYN',number=number,session_id=uid(),runtime_relative_path='Runs/'+rid+'/Attempts/'+aid,dispatch_at=stamp,started_at=stamp,finished_at=stamp,state='valid' if number==1 else 'request_failed',input_tokens=usage.get('input_tokens'),cached_input_tokens=usage.get('cached_input_tokens'),output_tokens=usage.get('output_tokens'),reasoning_tokens=usage.get('reasoning_output_tokens'),events_asset_id=self.r.asset(canonical({'type':'turn.completed','usage':usage})+'\n'))
        if kind=='participant' and number==1:
            import results
            raw=canonical(self.f.response(self.r.one('SELECT * FROM tasks WHERE id=?',(task['id'],))))
            self.r.db.execute('UPDATE attempts SET raw_response_asset_id=? WHERE id=?',(self.r.asset(raw),aid));self.r.db.commit()
            results.accept(self.r,task['id'],json.loads(raw),aid)
        return aid
    def test_freeze_prices_refresh_never_reprices_history(self):
        rid=self.f.run()['run_id'];first=pricing.catalog(self.r);self.attempt(rid);old=pricing.save_estimate(self.r,rid)
        changed=(ROOT/'Engine/pricing_source.md').read_bytes().replace(b'| gpt-6.1-sol | $2.00',b'| gpt-6.1-sol | $9.00',1)
        newer=pricing.save_catalog(self.r,changed)
        self.assertNotEqual(first['id'],newer['id']);self.assertEqual(pricing.save_estimate(self.r,rid),old)
        rid2=self.f.run()['run_id'];self.attempt(rid2);new=pricing.save_estimate(self.r,rid2)
        self.assertNotEqual(old['overall']['low'],new['overall']['low']);self.assertEqual(new['pricing']['id'],newer['id'])
        for table,key,value in [('pricing_catalogs','id',first['id']),('run_pricing','run_id',rid),('cost_estimates','id',old['id'])]:
            with self.assertRaises(sqlite3.IntegrityError):self.r.db.execute('DELETE FROM '+table+' WHERE '+key+'=?',(value,))
            self.r.db.rollback()
    def test_retry_smoke_missing_and_original_event_usage(self):
        rid=self.f.run()['run_id'];first=self.attempt(rid);self.attempt(rid,number=2);self.attempt(rid,kind='smoke');self.attempt(rid,number=3,usage={})
        e=pricing.save_estimate(self.r,rid)
        self.assertEqual(len(e['attempts']),4);self.assertEqual(e['coding']['measured_attempts'],2);self.assertTrue(e['coding']['partial']);self.assertEqual(e['connection_checks']['measured_attempts'],1)
        self.assertEqual(Decimal(e['overall']['low']),Decimal('.0531'));self.assertEqual(e['overall']['low'],e['overall']['high'])
        self.assertEqual(next(a for a in e['attempts'] if a['id']==first)['usage']['cache_write_input_tokens'],1000)
        self.assertIsNone(e['actual_api_charge']);self.assertTrue((self.r.root/'Runs'/rid/'Cost Estimates'/(e['id']+'.json')).exists())
        self.assertEqual(pricing.save_estimate(self.r,rid)['id'],e['id']);self.assertEqual(self.r.one('SELECT count(*) n FROM cost_estimates')['n'],1)
        self.assertIsNone(self.r.one('SELECT cost_amount FROM attempts LIMIT 1')['cost_amount'])
    def test_retrospective_explicit_unavailable_model_and_backup(self):
        # Emulate an earlier unbound run without changing any frozen coding data.
        rid=self.f.run(manual=True)['run_id'];self.r.db.execute("UPDATE runs SET execution_mode='model' WHERE id=?",(rid,));self.r.db.commit()
        self.assertIsNone(pricing.latest(self.r,rid));pricing.bind(self.r,rid,retrospective=True);self.attempt(rid)
        e=pricing.save_estimate(self.r,rid);self.assertTrue(e['basis']['retrospective'])
        backup=self.r.backup();db=sqlite3.connect(Path(backup['path'])/'Research.sqlite');self.assertEqual(db.execute('SELECT count(*) FROM cost_estimates').fetchone()[0],1);db.close()
        self.assertTrue(self.r.verify()['ok'])
    def test_unknown_model_does_not_borrow_price(self):
        rid=self.f.run(model='non-published-model')['run_id'];self.attempt(rid);e=pricing.save_estimate(self.r,rid)
        self.assertIsNone(e['overall']['low']);self.assertTrue(e['overall']['partial'])
    def test_export_companion_is_hashed_and_scoped(self):
        rid=self.f.run()['run_id'];self.attempt(rid);e=pricing.save_estimate(self.r,rid)
        out=Path(self.temp.name)/'Export';exporting.export(self.r,{'destination':str(out),'filters':{'run_id':rid}})
        values=[json.loads(l) for l in (out/'API Cost Estimates.jsonl').read_text().splitlines()]
        self.assertEqual(values,[e]);self.assertIn('API Cost Estimates.jsonl',json.loads((out/'Export Manifest.json').read_text())['file_sha256'])
    def test_refresh_failure_keeps_catalog(self):
        from server import Application
        # The save phase validates before opening a transaction.
        before=pricing.catalog(self.r)
        with self.assertRaises(ValueError):pricing.save_catalog(self.r,b'invalid')
        self.assertEqual(pricing.catalog(self.r),before)
    def test_live_progress_keeps_one_current_file_and_saves_on_completion(self):
        rid=self.f.run()['run_id'];self.attempt(rid)
        one=pricing.update_progress(self.r,rid);self.assertTrue(one['provisional'])
        self.attempt(rid,number=2);two=pricing.update_progress(self.r,rid)
        self.assertEqual(self.r.one('SELECT count(*) n FROM cost_estimates')['n'],0)
        self.assertEqual(two['overall']['measured_attempts'],2)
        self.assertTrue((self.r.root/'Runs'/rid/'Current API Estimate.json').exists())
        self.assertTrue(pricing.display(self.r,rid)['provisional'])
        self.r.db.execute("UPDATE runs SET state='completed' WHERE id=?",(rid,));self.r.db.commit()
        final=pricing.update_progress(self.r,rid)
        self.assertNotIn('provisional',final);self.assertEqual(self.r.one('SELECT count(*) n FROM cost_estimates')['n'],1)
        self.assertEqual(pricing.display(self.r,rid)['id'],final['id'])

    def test_public_download_rejects_unofficial_redirect(self):
        redirect=pricing.OfficialRedirects()
        with self.assertRaises(ValueError):redirect.redirect_request(None,None,302,'',{},'https://example.com/pricing')

if __name__=='__main__':unittest.main()
