"""Synthetic company evidence only. No provider requests or runtime writes."""
import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest

import collection_verification_gate_contextual as gate
import test_drive_package_blockers_v359 as legacy


class ProofBindingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        legacy.DrivePackageBlockersV359Tests()._write_fixture(self.root)
        self.file = self.root / gate.PROVIDER_PROOF_FILE
        self.snapshot = self.root / 'grading_company_updates.json'
        self.psa = json.loads(self.file.read_text())
        self.bgs = dict(self.psa, provider='BGS', source_id='bgs-pricing',
                        source_url='https://www.beckett.com/grading')
        data = json.loads(self.snapshot.read_text())
        data['sources']['bgs-pricing'] = dict(data['sources']['psa-us-pricing'],
            company='BGS', url=self.bgs['source_url'])
        self.snapshot.write_text(json.dumps(data))
        self.original = self.snapshot.read_bytes()
        self.now = dt.datetime(2026, 9, 29, 9, tzinfo=dt.timezone.utc)

    def evaluate(self, proof):
        self.file.write_text(proof if isinstance(proof, str) else json.dumps(proof))
        return gate._contextualize_blocked_provider(self.root, {
            'severity':'high', 'code':'GRADING_COMPANY_NO_HEALTHY_SOURCE',
            'companies':['BGS','PSA'], 'target':'grading_company_updates.json'}, self.now)

    def test_two_independent_providers_keep_runtime_degraded(self):
        rows, proofs = self.evaluate({'schema_version':2, 'providers':{'PSA':self.psa,'BGS':self.bgs}})
        self.assertEqual([p['provider'] for p in proofs], ['BGS','PSA'])
        self.assertEqual([r['severity'] for r in rows], ['medium'])
        self.assertEqual(self.snapshot.read_bytes(), self.original)

    def test_expired_or_wrong_company_stays_high(self):
        for bad in (dict(self.bgs, expires_at=self.bgs['observed_at']),
                    dict(self.bgs, source_url=self.psa['source_url']),
                    dict(self.bgs, facts_sha256='0'*64), self.psa):
            rows, proofs = self.evaluate({'schema_version':2, 'providers':{'PSA':self.psa, 'BGS':bad}})
            self.assertEqual([p['provider'] for p in proofs], ['PSA'])
            self.assertEqual((rows[0]['severity'], rows[0]['companies']), ('high',['BGS']))

    def test_wrong_host_credentials_and_abnormal_port(self):
        for url in (self.bgs['source_url'], 'https://user@psacard.com/p',
                    'https://www.psacard.com:8443/p', 'https://psacard.com:bad/p'):
            with self.subTest(url=url):
                self.assertFalse(self.evaluate(dict(self.psa, source_url=url))[1])

    def test_mixed_http_and_timeout_is_not_a_hard_block(self):
        data = json.loads(self.original)
        data['sources']['psa-us-pricing']['last_error'] += ' / TimeoutError'
        self.snapshot.write_text(json.dumps(data))
        self.assertFalse(self.evaluate(self.psa)[1])

    def test_duplicate_fields_or_invalid_policy(self):
        dup = '{"provider":"BGS",' + json.dumps(self.psa)[1:]
        for bad in (dup, dict(self.psa, schema_version=True),
                    dict(self.psa, policy=dict(self.psa['policy'], max_age_seconds=604800.5))):
            self.assertFalse(self.evaluate(bad)[1])
