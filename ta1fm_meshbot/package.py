"""Synchronize HA metadata and optionally package a release from version.py."""
import argparse
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED
from version import RELEASE, VERSION, TEST_NAME, REPOSITORY_NAME

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent

def replace_field(text, field, value):
    text, count = re.subn(rf'(?m)^{re.escape(field)}:.*$', f'{field}: "{value}"', text)
    if count != 1:
        raise SystemExit(f'Expected exactly one {field} field')
    return text

def render(path):
    return path.read_text(encoding='utf-8').replace('__VERSION__', VERSION).replace('__RELEASE__', RELEASE)

def generated_files():
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:-beta\d+(?:\.\d+)*)?', RELEASE):
        raise SystemExit('Invalid RELEASE')
    config = ROOT / 'config.yaml'
    text = config.read_text(encoding='utf-8')
    for field, value in [('version', RELEASE), ('name', TEST_NAME), ('panel_title', TEST_NAME)]:
        text = replace_field(text, field, value)
    repo_config = REPO / 'repository.yaml'
    return {
        config: text,
        repo_config: replace_field(repo_config.read_text(encoding='utf-8'), 'name', REPOSITORY_NAME),
        ROOT / 'README.md': render(ROOT / 'README.template.md'),
        REPO / 'README.md': render(REPO / 'README.template.md'),
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output_dir', nargs='?', type=Path, default=REPO)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--sync-only', action='store_true')
    group.add_argument('--check', action='store_true')
    args = parser.parse_args()
    generated = generated_files()
    stale = [p for p, data in generated.items() if not p.exists() or p.read_text(encoding='utf-8') != data]
    if args.check:
        if stale:
            raise SystemExit('Stale release metadata: '+', '.join(str(p.relative_to(REPO)) for p in stale))
        print(f'Release metadata OK: {RELEASE}')
        return
    for path in stale:
        path.write_text(generated[path], encoding='utf-8')
    if args.sync_only:
        print(f'Release metadata synchronized: {RELEASE}')
        return
    name = 'TA1FM_MeshBot_HA_v'+VERSION.replace(' ', '_')+'.zip'
    out = args.output_dir / name
    out.parent.mkdir(parents=True, exist_ok=True)
    files = ['Dockerfile','README.md','README.template.md','DOCS.md','bot.py','ai_task_bridge.py','pharmacy.py','aprs_bridge.py','quake_objects.py','CHANGELOG.md','telegram_bridge.py','cities.json','config.yaml','index.html','requirements.txt','version.py','package.py','test_ai_task_bridge.py','test_pharmacy.py','test_quake_objects.py','test_panel.js','test_release.py']
    with ZipFile(out, 'w', ZIP_DEFLATED) as z:
        for file in files:
            z.write(ROOT / file, 'ta1fm_meshbot/'+file)
        for file in ['README.md','README.template.md','repository.yaml']:
            z.write(REPO / file, file)
    print(out)

if __name__ == '__main__':
    main()
