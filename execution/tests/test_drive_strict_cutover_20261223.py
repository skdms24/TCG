"""Synthetic new-generation fixtures, no actual Drive, Git network or tablet."""
import hashlib,io,json, shutil,tarfile,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import tablet_gdrive_publish as p
import tablet_gdrive_sync as s
NEW="skdms24/TCG"
ROOT="TCG_Grader_Sync/skdms24-TCG"
class MigrationResume(unittest.TestCase):
    def exercise(self,kind,remote_root_name,repo,expected):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td); root=folder/'data';root.mkdir()
            for name in s.OUTPUTS:(root/name).write_text('{}')
            sha='854f5fd7c1799d38e96b308c377cd6dc5fd7925c'
            bundle,path,m=p.build_package(root,folder/'f',run_id='migration_fixture_01',main_sha=sha,run_gates=False)
            if kind=='overflow':
                data=b'{"rate":1e309}'
                (root/'exchange_rates.json').write_bytes(data)
                # Construct a synthetic legacy archive; retain exact size/hash checks.
                with tarfile.open(bundle,'w:gz') as archive:
                    for name in s.OUTPUTS:
                        payload=(root/name).read_bytes();info=tarfile.TarInfo(name);info.size=len(payload);archive.addfile(info,io.BytesIO(payload))
                m['bundle'].update(size=bundle.stat().st_size,sha256=s.sha256(bundle))
                for item in m['files']:
                    if item['name']=='exchange_rates.json':item.update(size=len(data),sha256=hashlib.sha256(data).hexdigest())
            m['repository']=repo;path.write_text(json.dumps(m))
            remote={bundle.name:bundle};uploads=[];reads=[]
            def exists(_remote,remote_root,name):
                self.assertEqual(remote_root,ROOT);return name in remote
            def upload(_remote,local,remote_root):
                self.assertEqual(remote_root,ROOT);self.assertNotIn(local.name,remote);uploads.append(local.name);remote[local.name]=local
            def read(_remote,remote_path,local):
                self.assertTrue(remote_path.startswith(ROOT+'/to_tablet/'));reads.append(Path(remote_path).name);shutil.copy2(remote[Path(remote_path).name],local)
            args={'remote_root':remote_root_name}
            args['_confirm_publication']=lambda:None
            with patch.object(p,'_remote_exists',side_effect=exists) as check,patch.object(p,'_upload_one',side_effect=upload),patch.object(s,'rclone_copyto',side_effect=read),patch.object(p,'prune_remote_drive',return_value={'status':'DRIVE_RETENTION_OK'}) as prune:
                if expected=='ok':
                    ret=p.upload_package(bundle,path,m,**args)
                    self.assertEqual(ret['status'],'DRIVE_RETENTION_OK');self.assertEqual(uploads,[path.name]);self.assertEqual(reads,[bundle.name,path.name]);prune.assert_called_once()
                else:
                    with self.assertRaisesRegex(ValueError,expected):
                        p.upload_package(bundle,path,m,**args)
                    self.assertEqual(uploads,[]);prune.assert_not_called()
                    self.assertEqual(reads,[bundle.name] if 'non-finite' in expected else [])
                    if 'non-finite' not in expected:check.assert_not_called()
    def test_new_root_resume_normal(self):self.exercise('normal',ROOT,NEW,'ok')
    def test_new_root_resume_overflow(self):self.exercise('overflow',ROOT,NEW,'non-finite JSON exponent')
    def test_old_root_no_transport(self):self.exercise('normal','TCG_Grader_Sync',NEW,'Drive root')
    def test_old_manifest_no_transport(self):self.exercise('normal',ROOT,'wlghks24/-tcg-grader','repository mismatch')
    def test_overflow_source_before_archive(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for name in s.OUTPUTS:(root/name).write_text('{}')
            (root/'exchange_rates.json').write_text('{"rate":1e309}')
            with self.assertRaisesRegex(ValueError,'invalid public JSON: exchange_rates.json') as err:p.validate_source_files(root)
            self.assertIn('non-finite JSON exponent',str(err.exception.__cause__))
    def test_live_main_rechecks_new_origin(self):
        sha='854f5fd7c1799d38e96b308c377cd6dc5fd7925c'
        with patch.object(p,'run',side_effect=['https://github.com/skdms24/TCG.git',sha+' refs/heads/main']) as calls:
            p._require_live_main(Path('.'),sha)
            self.assertEqual(calls.call_count,2)
        with patch.object(p,'run',return_value='https://github.com/wlghks24/-tcg-grader.git') as calls:
            with self.assertRaisesRegex(ValueError,'untrusted git origin'):
                p._require_live_main(Path('.'),sha)
            self.assertEqual(calls.call_count,1)
if __name__=='__main__':unittest.main()
