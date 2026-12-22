"""Export a runnable host-only Demo ZIP from an explicit list of public locations."""
import argparse
from datetime import datetime
from pathlib import Path
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'host'))
sys.path.insert(0,str(ROOT/'upstream_game'))
from chart_library import load_chart

FIXED=(
    'start_game.cmd','start_game_wifi.cmd','host/start_game.cmd',
    'host/requirements.txt','ble/host/requirements.txt',
    'ble/start_game_ble.cmd','ble/start_game_ble_dual.cmd',
    'ble/DEMO_PACKAGE.md','ble/DEMO_PREPARATION.md',
    'ble/DEMO_INTERFACE.md','ble/IMU_STARTUP.md','ble/RESET_DIAGNOSTICS.md',
    'ble/CONTENT_GUIDE.md','ble/PRIVATE_PRACTICE.md',
)
BLE_MODULES=('ble_game.py','ble_board.py','ble_probe.py','reset_cause.py',
             'chart_library.py','check_charts.py','demo_ui.py')
AUDIO={'.ogg','.wav','.mp3','.flac'}


def demo_files(project):
    """Only public runtime code and official content; never walk the whole project."""
    project=Path(project).resolve()
    paths=[project/name for name in FIXED]
    paths += [project/'ble/host'/name for name in BLE_MODULES]
    paths += [p for p in (project/'host').glob('*.py') if not p.name.startswith('test_')]
    for folder,suffixes in [
        ('ble/charts',{'.tja','.md'}),('ble/songs',AUDIO|{'.md'}),
        ('host/charts',{'.tja','.md'}),('host/songs',AUDIO|{'.md'}),
    ]:
        paths += [p for p in (project/folder).glob('*') if p.suffix.lower() in suffixes]
    # Preserve the fixed source snapshot and its attribution; no local runtime data.
    snapshot=project/'ble/upstream_game'
    paths += [p for p in snapshot.glob('*') if p.suffix in {'.py','.md','.json'}]
    for folder in ['charts','songs']:
        paths += [p for p in (snapshot/folder).glob('*') if p.suffix.lower() in AUDIO|{'.tja','.md'}]
    result={}
    for path in paths:
        relative=path.relative_to(project)
        current=project
        for part in relative.parts:
            current=current/part
            if current.is_symlink():
                raise ValueError(f'Demo sources must be regular files/directories: {relative}')
        if not path.is_file():
            raise ValueError(f'Missing Demo source: {relative}')
        if not path.resolve().is_relative_to(project):
            raise ValueError(f'Demo source escapes project: {relative}')
        result[relative.as_posix()]=path
    for prefix in ['ble','host']:
        charts=sorted((project/prefix/'charts').glob('*.tja'))
        if not charts:
            raise ValueError(f'No official charts in {prefix}/charts')
        for path in charts:
            chart,_=load_chart(path,songs_root=project/prefix/'songs')
            if chart.wave is not None and chart.wave.resolve() not in {p.resolve() for p in result.values()}:
                raise ValueError(f'Chart music is not in the export list: {path.name}')
    # Package README describes this host-only distribution, not firmware flashing.
    result['README.md']=project/'ble/DEMO_PACKAGE.md'
    return result


def export_demo(project,output):
    sources=demo_files(project)
    output=Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED) as archive:
        for name,path in sorted(sources.items()):
            archive.write(path,name)
    return len(sources)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'build/demo'/f'taiko-demo-host-{datetime.now():%Y%m%d-%H%M%S}.zip')
    args=parser.parse_args()
    try:
        count=export_demo(ROOT.parent,args.output)
    except (ValueError,OSError) as exc:
        parser.exit(1,f'Export failed: {exc}\n')
    print(f'Exported {count} public runtime files to {args.output}')


if __name__=='__main__':
    main()
