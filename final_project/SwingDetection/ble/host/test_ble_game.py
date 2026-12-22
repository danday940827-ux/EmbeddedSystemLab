import os
os.environ['SDL_VIDEODRIVER']='dummy'
os.environ['SDL_AUDIODRIVER']='dummy'

import asyncio
from collections import deque
import json
from pathlib import Path
import queue
import struct
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import ble_game
from ble_board import BLEBoardLink, BLEReceiver, DualBLEBoardLink
from board_events import Align, BoardEvent, BoardHit, Kind, PeakEvent


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.link=BLEBoardLink('AA:BB:CC:DD:EE:FF')

    def add(self,kind,payload,stamp,generation=1):
        self.link.events.put(BoardEvent(kind,payload,stamp,'ble-right','right',generation))

    def warm(self):
        self.add('connected','test',9000)
        for tick in (1000,2000,3000):
            self.add('board_status',(tick,'EVENT_ONLY'),tick+9000)
            self.add('ble_sync',{'clock_ready':True,'epoch':7,'snapshot_tick_ms':tick,
                'sample_ms':round(tick*1.02),'request_to_notify_ms':20},tick+9010)
        self.link.poll()

    def test_sample_clock_mapping_receipt_stamp_and_duplicate(self):
        self.warm()
        self.assertTrue(self.link.sample_clock_ready)
        self.add('don',PeakEvent(1,3060,7),12050)
        self.add('don',PeakEvent(1,3060,7),12070)
        hits=self.link.poll()
        self.assertEqual(len(hits),1)
        self.assertEqual(hits[0].host_ms[Align.RECEIVE],12050)
        self.assertAlmostEqual(hits[0].host_ms[Align.BOARD_CLOCK],12000)
        self.assertEqual((hits[0].hand,hits[0].device_id),('right','ble-right'))

    def test_reconnect_requires_fresh_clock_model_and_preserves_dedup(self):
        self.warm()
        self.add('ka',PeakEvent(2,3060,7),12050)
        self.link.poll()
        self.add('disconnected',None,12500)
        self.add('connected','test',13000,2)
        self.add('ka',PeakEvent(2,3060,7),13010,2)
        self.add('don',PeakEvent(3,4000,7),13020,2)
        hits=self.link.poll()
        self.assertEqual(len(hits),1)
        self.assertIsNone(hits[0].host_ms[Align.BOARD_CLOCK])
        self.assertFalse(self.link.sample_clock_ready)

    def test_reboot_heartbeat_resets_clock_and_event_ids(self):
        self.warm()
        self.add('don',PeakEvent(1,3060,7),12050)
        self.link.poll()
        self.add('board_status',(10,'EVENT_ONLY'),13000)
        self.add('don',PeakEvent(1,3060,7),13010)
        hits=self.link.poll()
        self.assertEqual(len(hits),1)
        self.assertFalse(self.link.sample_clock_ready)
        self.assertEqual(len(self.link.sync),1)

    def test_epoch_mismatch_falls_back_and_logs_counter(self):
        self.warm()
        self.add('don',PeakEvent(5,3060,8),12050)
        self.add('ble_heartbeat',{'queue_dropped':2,'send_failures':3},12050)
        hit=self.link.poll()[0]
        self.assertIsNone(hit.host_ms[Align.BOARD_CLOCK])
        self.assertEqual(self.link.last_counters['queue_dropped'],2)


class ConfigTests(unittest.TestCase):
    def test_no_wifi_board_offsets_and_separate_save(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'ble.json'
            stable=ble_game.ui.Config(board_offset_ms={a:777 for a in Align},key_offset_ms=4)
            with patch.object(ble_game.ui,'load_config',return_value=stable):
                config=ble_game.load_ble_config(path)
                self.assertEqual(config.board_offset_ms,{a:0 for a in Align})
                self.assertEqual(config.align,Align.RECEIVE)
                self.assertEqual(config.key_offset_ms,4)
                config=config.calibrated({Align.RECEIVE:21})
                ble_game.ui.save_config(path,config)
                saved=ble_game.load_ble_config(path)
                self.assertEqual(saved.board_offset_ms[Align.RECEIVE],21)
                self.assertEqual(saved.uncalibrated().board_offset_ms[Align.RECEIVE],0)
                self.assertEqual(stable.board_offset_ms[Align.RECEIVE],777)


class FakeClient:
    hand=2
    def __init__(self,*args,**kwargs):
        self.is_connected=True
        self.services=types.SimpleNamespace(get_service=lambda _:object())
    async def __aenter__(self): return self
    async def __aexit__(self,*args): self.is_connected=False
    async def start_notify(self,uuid,notify):
        self.notify=notify
        notify(None,struct.pack('<BBBBIIII',1,2,self.hand,1,0,1000,0,0))
        notify(None,struct.pack('<BBBBIIII',1,1,self.hand,1,1,990,1,1000))
    async def write_gatt_char(self,uuid,data,response):
        token=struct.unpack('<BI',data)[1]
        self.notify(None,struct.pack('<BBBBIIII',1,3,self.hand,1,token,1000,1,1000))


class WorkerTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self,hand,expected='right'):
        events=queue.Queue()
        receiver=BLEReceiver(events,'test',hand=expected)
        device=types.SimpleNamespace(address='test')
        class Client(FakeClient): pass
        Client.hand=hand
        async def select(): return device
        receiver._select_device=select
        fake=types.SimpleNamespace(BleakClient=Client)
        with patch.dict(sys.modules,bleak=fake):
            task=asyncio.create_task(receiver._supervise())
            for _ in range(30):
                if any(e.kind in ('don','ble_connection_error') for e in list(events.queue)):
                    break
                await asyncio.sleep(.01)
            receiver.stop_event.set()
            await asyncio.wait_for(task,1)
        return list(events.queue)

    async def test_worker_converts_notification_and_stops_cleanly(self):
        events=await self.exercise(2)
        hit=next(e for e in events if e.kind=='don')
        self.assertEqual(hit.payload,PeakEvent(1,990,1))
        self.assertEqual(hit.generation,1)
        self.assertGreater(hit.received_ms,0)

    async def test_wrong_hand_is_rejected_before_game_input(self):
        events=await self.exercise(1)
        self.assertFalse(any(e.kind in ('don','ka') for e in events))
        self.assertTrue(any(e.kind=='ble_connection_error' for e in events))

    async def test_left_hand_notification_is_accepted_on_left_link(self):
        events=await self.exercise(1,expected='left')
        hit=next(e for e in events if e.kind=='don')
        self.assertEqual(hit.hand,'left')

    async def test_scan_timeout_is_named_and_not_a_phantom_disconnect(self):
        events=queue.Queue()
        receiver=BLEReceiver(events)
        async def unavailable(): raise TimeoutError()
        receiver._select_device=unavailable
        fake=types.SimpleNamespace(BleakClient=FakeClient)
        with patch.dict(sys.modules,bleak=fake):
            task=asyncio.create_task(receiver._supervise())
            for _ in range(30):
                if any(e.kind=='ble_connection_error' for e in list(events.queue)):
                    break
                await asyncio.sleep(.01)
            receiver.stop_event.set()
            await asyncio.wait_for(task,1)
        rows=list(events.queue)
        self.assertEqual(next(e.payload for e in rows if e.kind=='ble_connection_error'),'TimeoutError')
        self.assertFalse(any(e.kind=='disconnected' for e in rows))


class DualTests(unittest.TestCase):
    def test_ids_and_disconnects_are_independent_and_hits_are_receipt_ordered(self):
        link=DualBLEBoardLink('right','left')
        for board,stamp in ((link.right,100),(link.left,90)):
            board.events.put(BoardEvent('connected','test',80,board.device_id,board.hand,1))
            board.events.put(BoardEvent('don',PeakEvent(1,1000,1),stamp,board.device_id,board.hand,1))
        hits=link.poll()
        self.assertEqual([hit.hand for hit in hits],['left','right'])
        self.assertEqual(len(link.sound_hits),2)
        for board in link.links:
            board.events.put(BoardEvent('don',PeakEvent(1,1000,1),120,board.device_id,board.hand,1))
        self.assertEqual(link.poll(),[])
        link.left.events.put(BoardEvent('disconnected',None,130,'ble-left','left',1))
        link.right.events.put(BoardEvent('ka',PeakEvent(2,1100,1),140,'ble-right','right',1))
        self.assertEqual([hit.hand for hit in link.poll()],['right'])
        self.assertTrue(link.right.connected)
        self.assertFalse(link.left.connected)
        self.assertTrue(link.connected)

    def test_dual_clock_readiness_requires_both_hands(self):
        link=DualBLEBoardLink()
        for board in link.links:
            board._handle('connected','test',0)
        for tick in (1000,2000,3000):
            link.right._handle('board_status',(tick,'EVENT_ONLY'),10000+tick)
            link.right._handle('ble_sync',{'clock_ready':True,'epoch':1,'snapshot_tick_ms':tick,
                'sample_ms':tick,'request_to_notify_ms':20},10000+tick)
        self.assertTrue(link.right.sample_clock_ready)
        self.assertFalse(link.sample_clock_ready)
        for tick in (2000,3000,4000):
            link.left._handle('board_status',(tick,'EVENT_ONLY'),20000+tick)
            link.left._handle('ble_sync',{'clock_ready':True,'epoch':1,'snapshot_tick_ms':tick,
                'sample_ms':tick+500,'request_to_notify_ms':25},20000+tick)
        self.assertTrue(link.sample_clock_ready)
        self.assertNotEqual(link.left.sync.to_host(3000),link.right.sync.to_host(3000))

    def test_same_address_is_rejected(self):
        with self.assertRaises(ValueError):
            DualBLEBoardLink('AA:BB','aa:bb')

    def test_dual_config_seeds_right_ble_calibration_without_writing_it(self):
        with tempfile.TemporaryDirectory() as directory:
            right=Path(directory)/'right.json'
            dual=Path(directory)/'dual.json'
            original=ble_game.BLEConfig(board_offset_ms={a:17 for a in Align})
            ble_game.ui.save_config(right,original)
            before=right.read_bytes()
            config=ble_game.load_ble_config(dual,seed_path=right)
            self.assertEqual(config.board_offset_ms[Align.RECEIVE],17)
            self.assertEqual(config.left_board_offset_ms[Align.RECEIVE],0)
            ble_game.ui.save_config(dual,config.calibrated({Align.RECEIVE:42},hand='left'))
            self.assertEqual(right.read_bytes(),before)
            self.assertEqual(ble_game.load_ble_config(dual).left_board_offset_ms[Align.RECEIVE],42)

    def test_upstream_runtime_and_difficulties_are_loaded(self):
        self.assertEqual(Path(ble_game.ui.__file__).resolve().parent,ble_game.UPSTREAM_GAME)
        hard=ble_game.ui.read_chart(ble_game.CHARTS/'ninja2_hard.tja')
        extreme=ble_game.ui.read_chart(ble_game.CHARTS/'ninja2_max.tja')
        self.assertEqual((len(hard.notes),len(extreme.notes)),(105,140))
        self.assertEqual(min(b.t_ms-a.t_ms for a,b in zip(hard.notes,hard.notes[1:])),250)
        self.assertEqual(min(b.t_ms-a.t_ms for a,b in zip(extreme.notes,extreme.notes[1:])),125)
        self.assertTrue(hard.wave.is_file())
        self.assertTrue(extreme.wave.is_file())

    def test_ble_chart_warnings_use_current_firmware_spacing(self):
        entries=ble_game.load_ble_entries(ble_game.CHARTS)
        self.assertGreaterEqual(len(entries),4)
        self.assertTrue(all(entry.chart is not None and not entry.warnings for entry in entries))

    def test_pinned_upstream_files_match_the_manifest(self):
        import hashlib
        manifest=json.loads((ble_game.UPSTREAM_GAME/'UPSTREAM.json').read_text(encoding='utf-8'))
        for name,expected in manifest['sha256'].items():
            with self.subTest(name=name):
                self.assertEqual(hashlib.sha256((ble_game.UPSTREAM_GAME/name).read_bytes()).hexdigest(),expected)


class FeedbackTests(unittest.TestCase):
    def run_entry_smoke(self,practice,empty=False):
        import subprocess
        script='''
import sys
from pathlib import Path
from unittest.mock import patch
root=Path(sys.argv[1])
sys.path.insert(0,str(root/'host'))
import ble_game
import pygame
folder=Path(sys.argv[2])
practice=sys.argv[3].startswith('private')
empty=sys.argv[3]=='private-empty'
private=folder/'private'
ble_game.PRIVATE=private
if practice and not empty:
    (private/'charts').mkdir(parents=True)
    (private/'charts/test.tja').write_text('TITLE:Private test'+chr(10)+'BPM:120'+chr(10)+'#START'+chr(10)+'1000,'+chr(10)+'#END',encoding='utf-8')
argv=['ble_game.py','--dual']+(['--practice'] if practice else [])
with patch.object(sys,'argv',argv), patch.object(ble_game,'DUAL_CONFIG_PATH',folder/'config.json'), patch.object(ble_game,'DUAL_LOG_DIR',folder/'logs'), patch.object(ble_game.DualBLEBoardLink,'start') as start, patch.object(ble_game.DualBLEBoardLink,'stop') as stop, patch.object(pygame.event,'get',side_effect=[[],[pygame.event.Event(pygame.QUIT)]]), patch.object(ble_game,'load_ble_entries',wraps=ble_game.load_ble_entries) as load, patch.object(ble_game.ui,'Game',wraps=ble_game.ui.Game) as construct:
    ble_game.main()
load.assert_called_once_with(private/'charts' if practice else ble_game.CHARTS,songs_root=private/'songs' if practice else ble_game.SONGS)
assert construct.call_args.kwargs['log_dir']==(private/'logs/dual_game' if practice else folder/'logs')
entries=construct.call_args.args[0]
if practice:
    assert len(entries)==(0 if empty else 1)
    if not empty:
        assert entries[0].chart.title=='Private test'
start.assert_called_once()
stop.assert_called_once()
assert pygame.display.get_surface() is None
'''
        with tempfile.TemporaryDirectory() as directory:
            mode='private-empty' if practice and empty else ('private' if practice else 'demo')
            result=subprocess.run([sys.executable,'-c',script,str(ble_game.ROOT),directory,mode],
                                  capture_output=True,text=True,errors='replace',timeout=45)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_dual_entry_opens_draws_and_closes_with_the_editable_library(self):
        self.run_entry_smoke(False)

    def test_private_entry_uses_only_private_content_and_logs(self):
        self.run_entry_smoke(True)

    def test_empty_private_library_opens_before_any_song_is_selected(self):
        self.run_entry_smoke(True,empty=True)

    def test_demo_entry_refuses_a_chart_outside_the_official_library(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'private.tja'
            path.write_text('TITLE:Private\nBPM:120\n#START\n1000,\n#END',encoding='utf-8')
            with patch.object(sys,'argv',['ble_game.py','--dual','--chart',str(path)]),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as error:
                ble_game.main()
            self.assertEqual(error.exception.code,2)

    def test_bad_music_path_is_visible_as_a_selection_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'bad.tja'
            path.write_text('TITLE:Missing music\nBPM:120\nWAVE:no.ogg\n#START\n1000,\n#END',encoding='utf-8')
            entries=ble_game.load_ble_entries(path.parent)
            self.assertEqual(len(entries),1)
            self.assertIsNone(entries[0].chart)
            self.assertIn('WAVE file not found',entries[0].error)

    def test_feedback_uses_original_receipt_timestamp(self):
        with tempfile.TemporaryDirectory() as directory:
            link=BLEBoardLink()
            hit=BoardHit(Kind.DON,9,500,{Align.RECEIVE:100,Align.BOARD_CLOCK:None},'ble-right','right',1,1)
            link.sound_hits=deque([hit])
            game=ble_game.ui.Game([],ble_game.BLEConfig(),link,log_dir=Path(directory))
            game.performance.enabled=True
            inner=types.SimpleNamespace(hit=lambda *_: 'judged')
            wrapped=ble_game.FeedbackSession(inner,game)
            with patch.object(ble_game,'host_ms',side_effect=[107,108]):
                self.assertEqual(wrapped.hit(ble_game.ui.Hit(0,Kind.DON,'board'),0),'judged')
            game.performance.close()
            import csv
            with game.performance.path.open(encoding='utf-8') as stream:
                row=next(csv.DictReader(stream))
            self.assertEqual(json.loads(row['payload'])['receive_to_call_ms'],7)

    def test_notification_adapter_reaches_real_game_judging_and_draw(self):
        import pygame
        ble_game.ui.init_audio()
        pygame.init()
        with tempfile.TemporaryDirectory() as directory:
            chart=ble_game.ui.parse_tja('TITLE:BLE test\nBPM:120\n#START\n1000,\n#END',Path(directory))
            link=BLEBoardLink()
            game=ble_game.ui.Game([],ble_game.BLEConfig(),link,log_dir=Path(directory))
            game.performance.enabled=True
            now=[100.0]
            scene=ble_game.ui.PlayScene(game,chart,clock=lambda:now[0])
            scene.session=ble_game.FeedbackSession(scene.session,game)
            now[0]=102.0
            link.events.put(BoardEvent('don',PeakEvent(1,1000,1),102000,'ble-right','right',1))
            surface=pygame.Surface(ble_game.ui.SIZE)
            result=ble_game.ui.step(game,scene,surface)
            ble_game.draw_ble_status(surface,game)
            self.assertIs(result,scene)
            self.assertEqual(scene.session.judge.score,1000000)
            self.assertTrue(scene.log.path.exists())
            scene.log.close()
            game.performance.close()


if __name__=='__main__':
    unittest.main()
