"""Verify all current release labels derive from the single RELEASE value."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile
from version import RELEASE, VERSION, TEST_NAME, REPOSITORY_NAME

ROOT=Path(__file__).resolve().parent
REPO=ROOT.parent

class TestRelease(unittest.TestCase):
    def test_generated_metadata(self):
        subprocess.run([sys.executable,str(ROOT/'package.py'),'--check'],check=True)
        config=(ROOT/'config.yaml').read_text()
        self.assertIn(f'version: "{RELEASE}"',config)
        self.assertIn(f'name: "{TEST_NAME}"',config)
        self.assertIn(f'panel_title: "{TEST_NAME}"',config)
        self.assertIn('slug: ta1fm_meshbot_beta11_test',config)
        self.assertIn('boot: manual',config)
        self.assertIn(f'name: "{REPOSITORY_NAME}"',(REPO/'repository.yaml').read_text())
        self.assertIn(VERSION,(ROOT/'README.md').read_text())
        self.assertIn(VERSION,(REPO/'README.md').read_text())
        html=(ROOT/'index.html').read_text().replace('__MESHBOT_VERSION__',VERSION)
        self.assertIn(f'<title>TA1FM MeshBot V{VERSION}</title>',html)
        self.assertIn(f'Home Assistant Edition • V{VERSION}',html)

    def test_arbitrary_version_sync_and_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/'repo'
            shutil.copytree(REPO,dest,ignore=shutil.ignore_patterns('.git','__pycache__','*.zip'))
            addon=dest/'ta1fm_meshbot'
            value=addon/'version.py'
            value.write_text(value.read_text().replace(RELEASE,'9.8.7-beta123'))
            cmd=[sys.executable,str(addon/'package.py')]
            self.assertNotEqual(subprocess.run(cmd+['--check'],capture_output=True).returncode,0)
            subprocess.run(cmd+['--sync-only'],check=True)
            subprocess.run(cmd+['--check'],check=True)
            subprocess.run(cmd+[tmp],check=True)
            cfg=(addon/'config.yaml').read_text()
            self.assertIn('version: "9.8.7-beta123"',cfg)
            self.assertIn('panel_title: "TA1FM MeshBot 9.8.7 BETA123 Test"',cfg)
            self.assertIn('slug: ta1fm_meshbot_beta11_test',cfg)
            self.assertIn('9.8.7 BETA123',(dest/'README.md').read_text())
            self.assertIn('9.8.7 BETA123',(addon/'README.md').read_text())
            self.assertIn('9.8.7 BETA123',(dest/'repository.yaml').read_text())
            archive=Path(tmp)/'TA1FM_MeshBot_HA_v9.8.7_BETA123.zip'
            with ZipFile(archive) as z:
                self.assertIsNone(z.testzip())
                self.assertIn('9.8.7-beta123',z.read('ta1fm_meshbot/config.yaml').decode())

if __name__=='__main__':
    unittest.main()
