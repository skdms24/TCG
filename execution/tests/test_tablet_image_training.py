"""Fixtures test mechanics only; never become production learning labels."""
import hashlib,io,json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from execution import tablet_image_training as t

class ImageTrainingTests(unittest.TestCase):
    def fixture(self,root):
        buffer=io.BytesIO();Image.new('RGB',(64,64),(10,60,100)).save(buffer,format='PNG');data=buffer.getvalue()
        (root/'raw.png').write_bytes(data)
        row={'review_method':'local_human_raw_photo_pair','mode':'raw','game':'pokemon','language':'JP','company':'PSA','certification_id':'123','card_identity':'set/card','image':'raw.png','image_sha256':hashlib.sha256(data).hexdigest()}
        manifest=root/'input.json';manifest.write_text(json.dumps({'schema':1,'rows':[row]}))
        return row,manifest,{'PSA|123':{'verified':True,'grade':9}}

    def test_real_photo_admission_and_official_registry_gate(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);row,m,reg=self.fixture(root)
            rows,rejected=t.load_rows(root,m,reg)
            self.assertEqual(1,len(rows));self.assertEqual({},rejected);self.assertEqual(t.FEATURE_WIDTH,len(rows[0]['x']))
            self.assertEqual([],t.load_rows(root,m,{})[0])
            row['mode']='slab';m.write_text(json.dumps({'schema':1,'rows':[row]}))
            self.assertIn('RAW_PHOTO_PAIR_REVIEW_REQUIRED',t.load_rows(root,m,reg)[1])

    def test_admitted_values_accumulate_and_never_enable_live_grading(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);row,m,reg=self.fixture(root)
            first=t.run(root,m,root/'out',train=True,registry=reg)
            self.assertEqual(1,first['accepted_photos']);self.assertFalse(first['production_model_changed'])
            self.assertTrue(all(not r['training_attempted'] for r in first['models']))
            self.assertTrue(all(r['rows_remaining']==999 for r in first['models']))
            (root/'raw.png').unlink() # Historical feature receipt remains auditable.
            second=t.run(root,m,root/'out',registry=reg)
            self.assertEqual(1,second['accepted_photos'])
            changed=t.run(root,m,root/'out',registry={})
            self.assertEqual(0,changed['accepted_photos'])

    def test_duplicate_hash_and_path_escape_do_not_add_labels(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);row,m,reg=self.fixture(root)
            m.write_text(json.dumps({'schema':1,'rows':[row,row]}))
            rows,errors=t.load_rows(root,m,reg)
            self.assertEqual(1,len(rows));self.assertEqual(1,errors['DUPLICATE_PHOTO_OR_CERT'])
            with self.assertRaises(ValueError):t.checked_path(root,'../photo.png')

    def test_cached_and_retained_receipts_reject_partition_and_hash_drift(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);_,m,reg=self.fixture(root)
            item=t.load_rows(root,m,reg)[0][0]
            full=m.read_text()
            for payload in (full, '{"schema":1,"rows":[]}'):
                m.write_text(payload)
                for field,value,reason in (
                    ('split','invalid','FEATURE_RECEIPT_PARTITION_MISMATCH'),
                    ('group','0'*64,'FEATURE_RECEIPT_PARTITION_MISMATCH'),
                    ('cert_group','0'*64,'FEATURE_RECEIPT_PARTITION_MISMATCH'),
                    ('image_hash','0'*64,'FEATURE_RECEIPT_HASH_MISMATCH'),
                ):
                    with self.subTest(active=payload==full,field=field):
                        altered=dict(item,**{field:value})
                        rows,rejected=t.load_rows(root,m,reg,{item['receipt_key']:altered})
                        self.assertFalse(rows)
                        self.assertIn(reason,rejected)

    def test_same_evaluation_skips_but_changed_partitions_reassess(self):
        rows=self.grade_fixture()
        with (tempfile.TemporaryDirectory() as d,
              patch.object(t,'fit',return_value={}) as fit,
              patch.object(t,'metrics',return_value={}),
              patch.object(t,'compare_and_select')):
            root=Path(d)
            def run(items):
                with patch.object(t,'load_rows',return_value=(items,{})):
                    result=t.run(root,root/'input.json',root/'out',train=True,registry={})
                return next(report for report in result['models'] if report['task']=='grade')
            self.assertTrue(run(rows)['training_attempted'])
            self.assertTrue(run(list(reversed(rows)))['training_skipped_unchanged_dataset'])
            swap={'train':'train','validation':'holdout','holdout':'validation'}
            self.assertTrue(run([dict(row,split=swap[row['split']]) for row in rows])['training_attempted'])
            self.assertEqual(2,sum(c.args[1]=='grade' for c in fit.call_args_list))

    def test_neural_optimization_and_budget(self):
        rows=[{'x':[0.]*192,'grade':1,'identity':'a'},{'x':[1.]*192,'grade':10,'identity':'b'}]*20
        grade=t.fit(rows,'grade',[],time.monotonic()+20)
        self.assertLess(t.predict(grade,rows[0]['x'])[0],t.predict(grade,rows[1]['x'])[0])
        identity=t.fit(rows,'identity',['a','b'],time.monotonic()+20)
        self.assertEqual(1,t.metrics(identity,rows)['accuracy'])
        with self.assertRaises(TimeoutError):t.fit(rows,'grade',[],time.monotonic()-1)

    def grade_fixture(self, *, biased=False):
        scope = ('pokemon', 'JP', 'PSA')
        rows = []
        for split, size in (('train', 800), ('validation', 100), ('holdout', 100)):
            identities = []
            serial = 0
            while len(identities) < 4:
                identity = f'{split}/card-{serial}'
                group = t.digest((scope, identity))
                serial += 1
                fold = int(group[:8], 16) % 10
                if ('holdout' if fold == 0 else 'validation' if fold == 1 else 'train') == split:
                    identities.append((identity, group))
            for offset in range(size):
                identity, group = identities[offset % 4]
                grade = ((10 if split == 'holdout' else 7.5) if biased
                         else (7.5 if offset % 4 < 2 else 10))
                cert = f'{split}-{offset}'
                rows.append(dict(scope=scope, identity=identity, group=group, grade=grade,
                                 image_hash=cert, receipt_key=cert, split=split,
                                 cert_group=t.digest((scope, cert))))
        return rows

    def evaluate_grade_fixture(self, rows):
        with (tempfile.TemporaryDirectory() as d,
              patch.object(t, 'load_rows', return_value=(rows, {})),
              patch.object(t, 'fit', side_effect=TimeoutError) as fit,
              patch.object(t, 'compare_and_select') as select):
            root = Path(d)
            result = t.run(root, root/'input.json', root/'output', train=True, registry={})
            select.assert_not_called()
        return (next(model for model in result['models'] if model['task'] == 'grade'),
                [call.args[0] for call in fit.call_args_list if call.args[1] == 'grade'])

    def test_grade_gate_holds_when_each_split_has_only_one_grade(self):
        report, attempts = self.evaluate_grade_fixture(self.grade_fixture(biased=True))
        self.assertEqual(report['class_counts'], {7: 900, 10: 100})
        self.assertEqual(report['splits'], {'train': 800, 'validation': 100, 'holdout': 100})
        self.assertEqual(report['gaps'], ['grade_support_missing_in_split'])
        self.assertEqual(report['grade_support_by_split']['train']['7.5'],
                         {'photos': 800, 'card_groups': 4})
        self.assertEqual(attempts, [])

    def test_grade_gate_allows_independent_support_without_reassignment(self):
        rows = self.grade_fixture()
        report, attempts = self.evaluate_grade_fixture(rows)
        self.assertEqual(report['gaps'], ['training_budget_exhausted'])  # fit was mocked
        self.assertEqual(attempts, [[row for row in rows if row['split'] == 'train']])
        self.assertEqual(report['grade_support_by_split']['holdout']['7.5'],
                         {'photos': 50, 'card_groups': 2})

    def test_grade_gate_holds_shared_card_groups_and_unassigned_rows(self):
        rows = self.grade_fixture()
        rows[-1]['identity'] = rows[0]['identity']
        rows[-2]['split'] = 'unknown'
        report, attempts = self.evaluate_grade_fixture(rows)
        self.assertIn('grade_partition_card_group_overlap_or_unassigned', report['gaps'])
        self.assertEqual(attempts, [])

    def test_many_photos_of_one_card_do_not_make_two_grade_groups(self):
        rows = self.grade_fixture()
        same_card = next(row['identity'] for row in rows
                         if row['split'] == 'holdout' and row['grade'] == 7.5)
        for row in rows:
            if row['split'] == 'holdout' and row['grade'] == 7.5:
                row['identity'] = same_card
        report, attempts = self.evaluate_grade_fixture(rows)
        self.assertEqual(report['grade_support_by_split']['holdout']['7.5'],
                         {'photos': 50, 'card_groups': 1})
        self.assertIn('grade_support_missing_in_split', report['gaps'])
        self.assertEqual(attempts, [])
