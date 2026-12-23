import tempfile, unittest, subprocess
from pathlib import Path
from unittest.mock import patch
from execution import tablet_diagnostic_summary as d
NEW='https://github.com/skdms24/TCG.git'
OLD='https://github.com/wlghks24/-tcg-grader.git'
class Test(unittest.TestCase):
    def execute(self,raw,resolved,expected,cron=True):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            text=f"0 8,20 * * * cd '{root}' && bash '{root}/TABLET_GDRIVE_SYNC.sh' >> '{Path.home()}/.local/state/tcg-grader/gdrive-sync-skdms24-TCG/cron.log' 2>&1"
            with patch.object(d.subprocess,'check_output',side_effect=[text if cron else '',raw,resolved]),patch.object(d,'snapshot',return_value={'supervisor':'HOLD','collection':'UNAVAILABLE'}),patch.object(d.subprocess,'run') as send:
                self.assertEqual(d.record(root,root,{}),'SENT' if expected else 'LOCAL_ONLY')
                if expected:
                    send.assert_called_once()
                    self.assertIn('gdrive:TCG_Grader_Sync/skdms24-TCG/receipts/',send.call_args.args[0][2])
                else:send.assert_not_called()
                self.assertTrue((root/d.NAME).is_file())
    def test_new(self):self.execute(NEW+'\n',NEW+'\n',True)
    def test_old(self):self.execute(OLD+'\n',OLD+'\n',False)
    def test_rewrite(self):self.execute(NEW+'\n',OLD+'\n',False)
    def test_multiple(self):self.execute(NEW+'\n'+OLD+'\n',NEW+'\n',False)
    def test_missing(self):self.execute(subprocess.CalledProcessError(1,'git'),'',False)
    def test_no_cron(self):self.execute(NEW+'\n',NEW+'\n',False,cron=False)
if __name__=='__main__':unittest.main(argv=[sys.argv[0]],verbosity=2)
