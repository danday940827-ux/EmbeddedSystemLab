from pathlib import Path
import tempfile
import unittest
import zipfile

from chart_library import load_chart
from export_demo import BLE_MODULES, FIXED, export_demo


class PrivatePracticeTests(unittest.TestCase):
    def make_project(self,directory):
        root=Path(directory)/'project'
        for name in list(FIXED)+['ble/host/'+n for n in BLE_MODULES]:
            path=root/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text('Public runtime fixture',encoding='utf-8')
        for prefix in ['ble','host']:
            (root/prefix/'charts').mkdir(parents=True)
            (root/prefix/'songs').mkdir(parents=True)
            (root/prefix/'charts/demo.tja').write_text('TITLE:Demo\nBPM:120\n#START\n1000,\n#END',encoding='utf-8')
            (root/prefix/'songs/public.ogg').write_bytes(b'public-audio-fixture')
        return root

    def test_export_excludes_private_content_logs_settings_backups_and_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            root=self.make_project(directory)
            for name in ['ble/private_practice/charts/secret.tja','ble/private_practice/songs/secret.ogg',
                         'ble/private_practice/logs/secret.csv','ble/local/config.json','ble/logs/private.csv',
                         'ble/build/right/before-ble.bin','ble/.venv/config','host/taiko_local.json',
                         'host/taiko_logs/private.csv','start_practice.cmd','other_private_folder/secret.txt']:
                path=root/name
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(b'PRIVATE_SENTINEL')
            output=Path(directory)/'demo.zip'
            export_demo(root,output)
            with zipfile.ZipFile(output) as archive:
                self.assertIn('ble/charts/demo.tja',archive.namelist())
                self.assertIn('ble/songs/public.ogg',archive.namelist())
                self.assertIn('start_game_wifi.cmd',archive.namelist())
                self.assertNotIn('start_practice.cmd',archive.namelist())
                self.assertTrue(all(b'PRIVATE_SENTINEL' not in archive.read(name) for name in archive.namelist()))

    def test_official_chart_cannot_reference_private_music(self):
        with tempfile.TemporaryDirectory() as directory:
            root=self.make_project(directory)
            audio=root/'ble/private_practice/songs/private.ogg'
            audio.parent.mkdir(parents=True)
            audio.write_bytes(b'PRIVATE_SENTINEL')
            chart=root/'ble/charts/demo.tja'
            chart.write_text('TITLE:Demo\nBPM:120\nWAVE:../private_practice/songs/private.ogg\n#START\n1000,\n#END',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'selected library'):
                load_chart(chart,songs_root=root/'ble/songs')
            output=Path(directory)/'demo.zip'
            with self.assertRaisesRegex(ValueError,'selected library'):
                export_demo(root,output)
            self.assertFalse(output.exists())

    def test_private_chart_can_reference_its_own_private_music(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'songs').mkdir()
            (root/'charts').mkdir()
            (root/'songs/music.ogg').write_bytes(b'private-fixture')
            path=root/'charts/practice.tja'
            path.write_text('TITLE:Private\nBPM:120\nWAVE:../songs/music.ogg\n#START\n1000,\n#END',encoding='utf-8')
            chart,warnings=load_chart(path,songs_root=root/'songs')
            self.assertEqual(chart.title,'Private')
            self.assertFalse(warnings)
