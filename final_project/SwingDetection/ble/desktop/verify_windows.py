"""Verify the real offline ZIP and installer inside workspace-only test folders."""
import hashlib
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

HERE=Path(__file__).resolve().parent
BLE=HERE.parent
PS=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'


def run(args,**kwargs):
    result=subprocess.run([str(x) for x in args],capture_output=True,text=True,encoding='utf-8',errors='replace',**kwargs)
    if result.returncode:
        raise RuntimeError(result.stdout+'\n'+result.stderr)
    return result.stdout


def main():
    latest=json.loads((BLE/'build/windows/latest.json').read_text(encoding='utf-8'))
    archive=Path(latest['zip'])
    testroot=BLE/'build/windows/validation'
    testroot.mkdir(parents=True,exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix='展示 解壓 ',dir=testroot))
    contents=folder/'cloud content'
    contents.mkdir()
    forbidden={'private_practice','logs','local','recordings','taiko_logs','build','.venv','__pycache__'}
    with zipfile.ZipFile(archive) as package:
        names=package.namelist()
        assert all(not (set(Path(name).parts)&forbidden) for name in names)
        assert all(not name.endswith(('.bin','.elf','.hex','.csv','.jsonl')) for name in names)
        assert all((folder/name).resolve().is_relative_to(folder.resolve()) for name in names)
        package.extractall(contents)
    source=next(contents.iterdir())
    alias=folder/'OneDrive desktop alias'
    print(run([PS,'-NoProfile','-ExecutionPolicy','Bypass','-File',HERE/'verify_paths.ps1',
               '-Installer',source/'install.ps1','-TestRoot',folder,'-Source',contents,'-Alias',alias]),flush=True)
    source=alias/source.name
    metadata=json.loads((source/'package.json').read_text(encoding='utf-8'))
    local_data=folder/'本機資料 local app data'
    incomplete=local_data/'TaikoDemo'/metadata['package_id']
    incomplete.mkdir(parents=True)
    (incomplete/'keep.txt').write_text('previous incomplete install: preserve')
    destination=incomplete.with_name(incomplete.name+'-retry-2')
    shortcuts=folder/'桌面 捷徑'
    install=[PS,'-NoProfile','-ExecutionPolicy','Bypass','-File',source/'install.ps1',
             '-ShortcutDirectory',shortcuts]
    install_env=dict(os.environ,LOCALAPPDATA=str(local_data))
    # Hold the same user-session mutex from a different process. Installation
    # must fail before copying anything, instead of racing a second installer.
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR]
    kernel.CreateMutexW.restype=wintypes.HANDLE
    kernel.ReleaseMutex.argtypes=[wintypes.HANDLE]
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    handle=kernel.CreateMutexW(None,True,'Local\\TaikoDemoInstaller-'+metadata['package_id'])
    assert handle
    try:
        result=subprocess.run([str(x) for x in install],env=install_env,capture_output=True)
        assert result.returncode!=0 and b'Another installation' in result.stderr
        assert not destination.exists()
    finally:
        kernel.ReleaseMutex(handle);kernel.CloseHandle(handle)
    print('Concurrent installer rejected without creating a target.',flush=True)
    print(run(install,env=install_env),flush=True)
    assert (incomplete/'keep.txt').read_text()=='previous incomplete install: preserve'
    assert sorted(p.name for p in incomplete.iterdir())==['keep.txt']
    print(run([PS,'-NoProfile','-ExecutionPolicy','Bypass','-File',HERE/'verify_shortcuts.ps1',
               '-Destination',destination,'-ShortcutDirectory',shortcuts]),flush=True)
    python=destination/'runtime/python.exe'
    print(run([python,'-X','utf8','-B',destination/'check_pc.py']),flush=True)
    env=dict(os.environ,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy')
    for mode in ('ble','wifi'):
        script='''
import sys,importlib.util
from pathlib import Path
from unittest.mock import patch
root=Path(sys.argv[1]);mode=sys.argv[2]
sys.path.insert(0,str(root/'app/host'))
sys.path.insert(0,str(root/'app/ble/host'))
import pygame
spec=importlib.util.spec_from_file_location('desktop_launch',root/'launch.py')
bootstrap=importlib.util.module_from_spec(spec);spec.loader.exec_module(bootstrap)
if mode=='ble':
    import ble_game as game
    link=game.DualBLEBoardLink
    ui=game.ui
    argv=['launch.py']
else:
    import taiko_game as game
    link=game.DualBoardLink
    ui=game
    argv=['launch.py','--wifi']
# Simulate a Windows PC without any of the game's preferred CJK fonts.
ui.FONT_FILES=()
bootstrap.configure_font(ui)
assert Path(ui.font_path()).resolve()==(root/'fonts/NotoSansCJKtc-Regular.otf').resolve()
with patch.object(sys,'argv',argv),patch.object(link,'start'),patch.object(link,'stop'),patch.object(pygame.event,'get',side_effect=[[],[pygame.event.Event(pygame.QUIT)]]):
    bootstrap.main()
if mode=='ble':
    assert len(game.load_ble_entries(root/'app/ble/charts',songs_root=root/'app/ble/songs'))==4
assert not (root/'app/ble/private_practice').exists()
print(mode,'installed menu startup passed; transport substituted')
'''
        output=run([python,'-X','utf8','-B','-c',script,destination,mode],env=env,timeout=45)
        (folder/(mode+'-menu-smoke.txt')).write_text(output,encoding='utf-8')
        print(output.splitlines()[-1],flush=True)
    calibration=destination/'app/ble/local/taiko_ble_dual.json'
    calibration.parent.mkdir(parents=True,exist_ok=True)
    calibration.write_text('{"installation_test":"keep"}',encoding='utf-8')
    print(run(install,env=install_env),flush=True)
    assert calibration.read_text(encoding='utf-8')=='{"installation_test":"keep"}'
    assert not incomplete.with_name(incomplete.name+'-retry-3').exists()
    existing=folder/'unrelated existing folder'
    existing.mkdir()
    marker=existing/'keep.txt';marker.write_text('untouched')
    result=subprocess.run([str(x) for x in [PS,'-NoProfile','-ExecutionPolicy','Bypass','-File',source/'install.ps1',
                           '-Destination',existing,'-NoShortcuts']],capture_output=True)
    assert result.returncode!=0 and marker.read_text()=='untouched'
    (source/'app/ble/charts/demo.tja').write_text('tampered')
    rejected=folder/'must not be created'
    result=subprocess.run([str(x) for x in [PS,'-NoProfile','-ExecutionPolicy','Bypass','-File',source/'install.ps1',
                           '-Destination',rejected,'-NoShortcuts']],capture_output=True)
    assert result.returncode!=0 and not rejected.exists()
    report={'zip':str(archive),'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
            'privacy_audit':True,'unicode_space_path_install':True,'shortcuts_verified':True,
            'cloud_reparse_metadata_allowed':True,'linked_ancestor_install':True,
            'nested_junction_and_traversal_rejected':True,
            'default_incomplete_install_recovered':True,'incomplete_folder_preserved':True,
            'concurrent_installation_rejected':True,
            'ble_and_wifi_menu_smoke_with_substituted_transport':True,
            'reinstall_preserves_calibration':True,'unrelated_destination_preserved':True,
            'tampered_source_rejected_before_install':True,'test_folder':str(folder)}
    (BLE/'build/windows/verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True,indent=2),flush=True)


if __name__=='__main__': main()
