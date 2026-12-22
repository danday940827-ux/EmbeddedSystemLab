"""Build an offline Windows x64 Demo using only export_demo's public allowlist.

Build machine needs Internet. Target PC needs neither Python nor pip.
No firmware is built or flashed. Outputs and downloaded dependencies stay in build/.
"""
from datetime import datetime, timezone
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
import zipfile

HERE=Path(__file__).resolve().parent
BLE=HERE.parent
PROJECT=BLE.parent
sys.path.insert(0,str(BLE/'host'))
from export_demo import demo_files

PYTHON_VERSION='3.14.11'
PYTHON_SHA256='52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964'
PYTHON_URL=f'https://www.python.org/ftp/python/{PYTHON_VERSION}/python-{PYTHON_VERSION}-embed-amd64.zip'
PIP_VERSION='25.3'
REQUIREMENTS=[line.strip() for line in (HERE/'requirements.lock').read_text(encoding='utf-8').splitlines()
              if line.strip() and not line.startswith('#')]
FORBIDDEN={'private_practice','logs','local','recordings','taiko_logs','.venv','__pycache__'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download(url,path,sha256):
    if not path.exists():
        print('Downloading',url,flush=True)
        with urllib.request.urlopen(url,timeout=90) as response:
            data=response.read()
        if hashlib.sha256(data).hexdigest()!=sha256:
            raise ValueError('Download checksum mismatch: '+path.name)
        path.write_bytes(data)
    if digest(path)!=sha256:
        raise ValueError('Cached checksum mismatch: '+path.name)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,default=PROJECT,help='Public source project to package')
    args=parser.parse_args()
    project=args.project.resolve()
    if sys.platform!='win32':
        raise SystemExit('Build this Windows package on Windows x64')
    cache=BLE/'build/windows/cache'
    cache.mkdir(parents=True,exist_ok=True)
    python_zip=cache/f'python-{PYTHON_VERSION}-embed-amd64.zip'
    download(PYTHON_URL,python_zip,PYTHON_SHA256)
    font=cache/'NotoSansCJKtc-Regular.otf'
    font_license=cache/'NotoSansCJK-LICENSE.txt'
    font_base='https://raw.githubusercontent.com/notofonts/noto-cjk/Sans2.004/'
    download(font_base+'Sans/OTF/TraditionalChinese/NotoSansCJKtc-Regular.otf',font,
             'dce08bd4fd91aa8aa76ed8fea4b694c2dfb8550f67871e326843212ddbeb88b4')
    download(font_base+'LICENSE',font_license,
             '6a73f9541c2de74158c0e7cf6b0a58ef774f5a780bf191f2d7ec9cc53efe2bf2')
    with urllib.request.urlopen(f'https://pypi.org/pypi/pip/{PIP_VERSION}/json',timeout=30) as response:
        pip_info=json.load(response)
    wheel=next(f for f in pip_info['urls'] if f['filename'].endswith('py3-none-any.whl'))
    pip_wheel=cache/wheel['filename']
    download(wheel['url'],pip_wheel,wheel['digests']['sha256'])
    package_id='TaikoDemo-v1.3-win64-'+datetime.now().strftime('%Y%m%d-%H%M%S')
    folder=BLE/'build/windows'/package_id
    folder.mkdir(exist_ok=False)
    app=folder/'app'
    for name,source in demo_files(project).items():
        if set(Path(name).parts)&FORBIDDEN:
            raise ValueError('Private path in public export: '+name)
        destination=app/name
        destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(source,destination)
    runtime=folder/'runtime'
    runtime.mkdir()
    with zipfile.ZipFile(python_zip) as archive:
        for name in archive.namelist():
            if Path(name).is_absolute() or '..' in Path(name).parts:
                raise ValueError('Unsafe Python archive entry')
        archive.extractall(runtime)
    pth=runtime/'python314._pth'
    portable_paths='python314.zip\n.\nLib/site-packages\n../app/ble/host\n../app/host\nimport site\n'
    # pip runs only while building, using this interpreter's own environment.
    # The bootstrap wheel is never included in the distribution.
    pth.write_text(portable_paths+str(pip_wheel.resolve())+'\n',encoding='utf-8')
    try:
        subprocess.run([str(runtime/'python.exe'),'-X','utf8','-B','-m','pip','install',
                        '--disable-pip-version-check','--only-binary=:all:','--no-compile',
                        '--no-cache-dir','--target',str(runtime/'Lib/site-packages'),
                        '--report',str(cache/(package_id+'-pip-report.json')),*REQUIREMENTS],check=True)
    finally:
        pth.write_text(portable_paths,encoding='utf-8')
    for name in ['INSTALL.cmd','install.ps1','start_game.cmd','start_game_wifi.cmd',
                 'CHECK_PC.cmd','check_pc.py','launch.py','README_zh-TW.txt']:
        shutil.copy2(HERE/'templates'/name,folder/name)
    (folder/'fonts').mkdir()
    shutil.copy2(font,folder/'fonts'/font.name)
    shutil.copy2(font_license,folder/'fonts/LICENSE.txt')
    probe=subprocess.check_output([str(runtime/'python.exe'),'-X','utf8','-B','-c',
        'import importlib.metadata as m,json,struct,sys; import pygame,bleak,serial; '
        'assert struct.calcsize("P")==8; assert sys.flags.isolated; '
        'print(json.dumps({d.metadata["Name"]:d.version for d in m.distributions()}))'],
        text=True,encoding='utf-8')
    versions=json.loads(probe.splitlines()[-1])
    metadata={'package_id':package_id,'game_version':'1.3','firmware_baseline':'BLE 0.1.3 (pre-flashed)',
              'platform':'Windows 10/11 x64','python_version':PYTHON_VERSION,
              'python_url':PYTHON_URL,'python_sha256':PYTHON_SHA256,
              'dependencies':versions,'created_utc':datetime.now(timezone.utc).isoformat(),
              'source_commit':None,'contains_firmware':False,'contains_private_library':False}
    repo=project.parents[1] if project.parent.name=='final_project' else None
    if repo and (repo/'.git').exists():
        metadata['source_commit']=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
    (folder/'package.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (folder/'THIRD_PARTY.txt').write_text(
        'Python: runtime/LICENSE.txt; https://www.python.org/\n'
        'Python package licenses: runtime/Lib/site-packages/*.dist-info/\n'
        'pygame-ce sources: https://github.com/pygame-community/pygame-ce\n'
        'Noto Sans CJK TC (SIL OFL 1.1): fonts/LICENSE.txt; https://github.com/notofonts/noto-cjk\n'
        'Official song credits: app/ble/songs/CREDITS.md\n'
        'Game source and upstream attribution: app/ble/upstream_game/\n',encoding='utf-8')
    manifest={str(path.relative_to(folder)).replace('\\','/'):digest(path)
              for path in sorted(folder.rglob('*')) if path.is_file()}
    if any(set(Path(name).parts)&FORBIDDEN for name in manifest):
        raise ValueError('Unexpected local runtime state in package')
    (folder/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    output=folder.parent/(folder.name+'.zip')
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(folder.rglob('*')):
            if path.is_file(): archive.write(path,package_id+'/'+path.relative_to(folder).as_posix())
    output.with_suffix('.zip.sha256').write_text(digest(output)+'  '+output.name+'\n',encoding='ascii')
    (BLE/'build/windows/latest.json').write_text(json.dumps({'folder':str(folder),'zip':str(output)},indent=2)+'\n')
    print('Built offline installer:',output,flush=True)


if __name__=='__main__': main()
