import os
os.environ['SDL_VIDEODRIVER']='dummy'
os.environ['SDL_AUDIODRIVER']='dummy'

from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import pygame
import ble_game
import demo_ui

ui=ble_game.ui


class DemoPresentationTests(unittest.TestCase):
    def setUp(self):
        ui.init_audio();pygame.init()
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        self.config=ble_game.BLEConfig(key_offset_ms=-5,board_offset_ms={a:-25 for a in ui.Align},
                                       left_board_offset_ms={a:-14 for a in ui.Align})
        entries=ble_game.load_ble_entries(ble_game.CHARTS,songs_root=ble_game.SONGS)
        self.game=ui.Game(entries,self.config,ble_game.DualBLEBoardLink(),config_path=self.folder/'ble.json',log_dir=self.folder/'logs')
        self.addCleanup(self.game.performance.close)
        self.surface=pygame.Surface(ui.SIZE)

    def test_calibration_and_sync_shortcuts_remain_available(self):
        scene=demo_ui.SelectScene(self.game)
        for key,name in [(pygame.K_c,'CalibrationScene'),(pygame.K_v,'SyncScene')]:
            with self.subTest(name=name),patch.object(ui,name,return_value='opened') as action:
                self.assertEqual(scene.on_key(key),'opened')
                action.assert_called_once_with(self.game)
        old=self.game.config.align
        scene.on_key(pygame.K_TAB)
        self.assertIsNot(self.game.config.align,old)

    def test_start_is_not_blocked_by_a_missing_ble_connection(self):
        scene=demo_ui.SelectScene(self.game)
        with patch.object(ui,'PlayScene',return_value='playing') as start:
            self.assertEqual(scene.on_key(pygame.K_RETURN),'playing')
            start.assert_called_once_with(self.game,self.game.entries[0].chart)

    def test_reset_shows_and_applies_ble_defaults_and_keeps_backup(self):
        scene=demo_ui.SelectScene(self.game)
        rows=demo_ui.reset_rows(self.game.config)
        self.assertEqual([default for _,_,default in rows],[0]*6)
        ui.save_config(self.game.config_path,self.game.config)
        original=self.game.config_path.read_bytes()
        scene.on_key(pygame.K_r)
        self.assertTrue(scene.confirming_reset)
        scene.frame(self.surface,[])
        scene.on_key(pygame.K_RETURN)
        self.assertEqual(self.game.config.board_offset_ms,{a:0 for a in ui.Align})
        self.assertEqual(self.game.config.left_board_offset_ms,{a:0 for a in ui.Align})
        self.assertEqual(self.game.config_path.with_suffix('.json.bak').read_bytes(),original)

    def test_reset_cancel_keeps_existing_values(self):
        scene=demo_ui.SelectScene(self.game)
        scene.on_key(pygame.K_r)
        self.assertIs(scene.on_key(pygame.K_ESCAPE),scene)
        self.assertEqual(self.game.config,self.config)
        self.assertFalse(scene.confirming_reset)

    def test_scene_adaptation_preserves_selection_and_judge(self):
        self.game.selected=2
        original=ui.SelectScene(self.game);original.confirming_reset=True
        scene=demo_ui.adapt_scene(original)
        self.assertIsInstance(scene,demo_ui.SelectScene)
        self.assertTrue(scene.confirming_reset)
        self.assertEqual(scene.game.selected,2)
        chart=self.game.entries[0].chart;judge=ui.Judge(chart)
        result=demo_ui.adapt_scene(ui.ResultScene(self.game,chart,judge,self.folder/'hits.csv',3))
        self.assertIs(result.judge,judge)
        self.assertEqual(result.fallbacks,3)
        self.assertIs(result.frame(self.surface,[]),result)
        back=demo_ui.adapt_scene(result.on_key(pygame.K_ESCAPE))
        self.assertIsInstance(back,demo_ui.SelectScene)
        with patch.object(ui,'PlayScene',return_value='again') as replay:
            self.assertEqual(result.on_key(pygame.K_SPACE),'again')
            replay.assert_called_once_with(self.game,chart)

    def test_long_list_and_title_fit_without_changing_selection(self):
        chart=self.game.entries[0].chart
        self.game.entries=[ui.Entry(Path(f'custom_{i}.tja'),chart) for i in range(12)]
        self.game.selected=11
        scene=demo_ui.SelectScene(self.game)
        self.assertIs(scene.frame(self.surface,[]),scene)
        rect=demo_ui.text(self.surface,'很長的曲目名稱'*30,32,demo_ui.WHITE,(0,0),width=260)
        self.assertLessEqual(rect.width,260)
        self.assertEqual(self.game.selected,11)

    def test_connection_warning_is_not_painted_as_ready_green(self):
        board=SimpleNamespace(error=None,connected=True,sample_clock_ready=True,warning='',last_counters=None,latest_rtt_ms=22)
        self.assertEqual(demo_ui.board_state(board)[2],demo_ui.GREEN)
        board.warning='連線延遲：超過 3 秒未收到心跳'
        self.assertEqual(demo_ui.board_state(board)[2],demo_ui.AMBER)
        board.connected=False
        self.assertEqual(demo_ui.board_state(board)[2],demo_ui.RED)

    def test_clickable_buttons_use_existing_start_and_calibration_actions(self):
        scene=demo_ui.SelectScene(self.game)
        with patch.object(ui,'CalibrationScene',return_value='calibration') as cal:
            self.assertEqual(scene.on_click(scene.CAL.center),'calibration')
            cal.assert_called_once_with(self.game)
