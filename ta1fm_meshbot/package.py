"""Build the HA addon ZIP from the single version.py release variable."""
from pathlib import Path
import re
import sys
from zipfile import ZipFile, ZIP_DEFLATED
from version import RELEASE, VERSION

ROOT=Path(__file__).resolve().parent
if not re.fullmatch(r'\d+\.\d+\.\d+(?:-beta\d+(?:\.\d+)*)?', RELEASE):
    raise SystemExit('Invalid RELEASE')
config=ROOT/'config.yaml'
text,n=re.subn(r'(?m)^version:.*$',f'version: "{RELEASE}"',config.read_text())
if n!=1: raise SystemExit('Expected one config version')
config.write_text(text)
(ROOT/'README.md').write_text((ROOT/'README.template.md').read_text().replace('__VERSION__',VERSION).replace('__RELEASE__',RELEASE))
name='TA1FM_MeshBot_HA_v'+VERSION.replace(' ','_')+'.zip'
out=(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT.parent)/name
files=['Dockerfile','README.md','README.template.md','bot.py','ai_task_bridge.py','aprs_bridge.py','quake_objects.py','CHANGELOG.md','telegram_bridge.py','cities.json','config.yaml','index.html','requirements.txt','version.py','package.py']
with ZipFile(out,'w',ZIP_DEFLATED) as z:
    for file in files: z.write(ROOT/file,'ta1fm_meshbot/'+file)
print(out)


