"""Single/dual BLE Taiko game; pinned upstream game, stable Wi-Fi untouched."""
import argparse
import dataclasses
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
STABLE_HOST = ROOT.parent / 'host'
sys.path.insert(0, str(STABLE_HOST))
UPSTREAM_GAME = ROOT/'upstream_game'
sys.path.insert(0, str(UPSTREAM_GAME))

import pygame
import taiko_game as ui
import demo_ui
from chart_library import CHARTS, SONGS, PRIVATE, load_chart
from board_events import Align, host_ms
from ble_board import BLEBoardLink, DualBLEBoardLink

CONFIG_PATH = ROOT/'local/taiko_ble_right.json'
LOG_DIR = ROOT/'logs/game'
DUAL_CONFIG_PATH = ROOT/'local/taiko_ble_dual.json'
DUAL_LOG_DIR = ROOT/'logs/dual_game'


def load_ble_entries(directory, *, songs_root=None):
    # Current Peak V1 firmware accepts peaks >=80 ms apart. The older game's
    # 500 ms warning belongs to a previous detector, not this BLE firmware.
    entries=[]
    for path in sorted(directory.glob('*.tja')):
        try:
            if path.resolve().parent != directory.resolve():
                raise ValueError('chart must stay inside the selected charts directory')
            chart, warnings=load_chart(path,songs_root=songs_root)
            entries.append(ui.Entry(path,chart,warnings=warnings))
        except (ValueError, OSError) as exc:
            entries.append(ui.Entry(path,None,str(exc)))
    return entries


@dataclasses.dataclass(frozen=True)
class BLEConfig(ui.Config):
    board_offset_ms: dict = dataclasses.field(default_factory=lambda: {a:0.0 for a in Align})
    left_board_offset_ms: dict = dataclasses.field(default_factory=lambda: {a:0.0 for a in Align})

    def uncalibrated(self):
        defaults = BLEConfig()
        return dataclasses.replace(self, visual_offset_ms=0.0, key_offset_ms=0.0,
                                   board_offset_ms=defaults.board_offset_ms,
                                   left_board_offset_ms=defaults.left_board_offset_ms)


def load_ble_config(path=CONFIG_PATH, *, seed_path=None):
    # Copy only host audio/display preferences on first launch. Board calibration is separate.
    stable = ui.load_config(STABLE_HOST/'taiko_local.json')
    default = BLEConfig(key_offset_ms=stable.key_offset_ms, visual_offset_ms=stable.visual_offset_ms)
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            raise ValueError('config must be an object')
    except FileNotFoundError:
        if seed_path is not None and seed_path.exists():
            return load_ble_config(seed_path)
        return default
    except (ValueError, OSError) as exc:
        print(f'BLE config: {exc}; using BLE defaults', flush=True)
        return default
    values = {}
    for key, parse in ui.CONFIG_KEYS.items():
        if key not in data:
            continue
        try:
            if key in ('board_offset_ms','left_board_offset_ms'):
                parsed = {a:float(data[key].get(a.value,0.0)) for a in Align}
                if any(not math.isfinite(v) or abs(v)>1000 for v in parsed.values()):
                    raise ValueError('implausible board offset')
            else:
                parsed = parse(data[key])
                if isinstance(parsed,float) and (not math.isfinite(parsed) or abs(parsed)>1000):
                    raise ValueError('implausible setting')
            values[key] = parsed
        except (ValueError,TypeError,AttributeError):
            print(f'Ignoring invalid BLE config key: {key}',flush=True)
    return dataclasses.replace(default, **values)


def draw_ble_status(surface, game):
    link = game.link
    pygame.draw.rect(surface,ui.STATUS_BG,(0,ui.H-ui.STATUS_H,ui.W,ui.STATUS_H))
    if isinstance(link,DualBLEBoardLink):
        parts=[]
        warnings=[]
        for label,board in zip(('右手','左手'),link.links):
            if board.error:
                state='錯誤';warnings.append(f'{label}：{board.error}')
            elif not board.connected:
                state='連線中'
                if board.connection_notice: warnings.append(f'{label}：{board.connection_notice}')
            else:
                state='對時就緒' if board.sample_clock_ready else '對時中'
                if board.latest_rtt_ms is not None: state+=f'／往返 {board.latest_rtt_ms:.0f} ms'
            parts.append(f'{label} {state}')
            if board.warning: warnings.append(f'{label}：{board.warning}')
            if board.last_counters and (board.last_counters['queue_dropped'] or board.last_counters['send_failures']):
                warnings.append(f"{label}累計丟棄 {board.last_counters['queue_dropped']}／送出失敗 {board.last_counters['send_failures']}")
        ui.draw_text(surface,'BLE 雙手　'+'　'.join(parts)+f'　計時：{ui.ALIGN_NAMES[game.config.align]}',18,ui.WHITE,
                     (16,ui.H-ui.STATUS_H+14),'midleft')
        if warnings: ui.draw_text(surface,'／'.join(warnings),16,ui.AMBER,(16,ui.H-14),'midleft')
        return
    if link.error:
        text,color=f'BLE 右手：{link.error}',ui.ERROR
    elif not link.connected:
        text,color=f'BLE 右手：連線中　{link.connection_notice}',ui.AMBER
    else:
        timing='對時就緒' if link.sample_clock_ready else '對時中'
        rtt='' if link.latest_rtt_ms is None else f'　同步往返 {link.latest_rtt_ms:.0f} ms'
        text,color=f'BLE 右手：已連線／事件模式／{timing}{rtt}　計時：{ui.ALIGN_NAMES[game.config.align]}',ui.WHITE
    ui.draw_text(surface,text,18,color,(16,ui.H-ui.STATUS_H+14),'midleft')
    warning=link.warning
    if link.last_counters and (link.last_counters['queue_dropped'] or link.last_counters['send_failures']):
        warning += f"　板端累計丟棄 {link.last_counters['queue_dropped']}／送出失敗 {link.last_counters['send_failures']}"
    if warning:
        ui.draw_text(surface,warning,16,ui.AMBER,(16,ui.H-14),'midleft')


class FeedbackSession:
    """Measure the unchanged play session's sound/flash submission call, not speaker onset."""
    def __init__(self, inner, game):
        self.inner,self.game=inner,game

    def __getattr__(self,name):
        return getattr(self.inner,name)

    def hit(self,hit,now_ms):
        begin=host_ms()
        result=self.inner.hit(hit,now_ms)
        end=host_ms()
        if hit.source=='board' and self.game.link.sound_hits:
            board=self.game.link.sound_hits.popleft()
            self.game.performance.write('ble_feedback_call',board.device_id,board.generation,
                board.host_ms[Align.RECEIVE],{'event_id':board.event_id,'epoch':board.sample_epoch,
                'call_begin_ms':begin,'call_end_ms':end,
                'receive_to_call_ms':begin-board.host_ms[Align.RECEIVE]})
        return result


def run(screen, game, *, auto_chart=None):
    clock=pygame.time.Clock()
    scene=ui.SelectScene(game)
    started=False
    while True:
        for event in pygame.event.get():
            if event.type==pygame.QUIT:
                return
            if event.type==pygame.KEYDOWN:
                scene=scene.on_key(event.key)
                if scene is None:
                    return
            if event.type==pygame.MOUSEBUTTONDOWN and event.button==1 and hasattr(scene,'on_click'):
                scene=scene.on_click(event.pos)
        if getattr(game,'demo_presentation',False):scene=demo_ui.adapt_scene(scene)
        if auto_chart and not started and game.link.sample_clock_ready:
            scene=ui.PlayScene(game,load_chart(auto_chart,songs_root=game.library_songs)[0])
            started=True
        playing=isinstance(scene,ui.PlayScene)
        if playing and not isinstance(scene.session,FeedbackSession):
            scene.session=FeedbackSession(scene.session,game)
            game.performance.write('ble_play_start',payload={'title':scene.session.chart.title,
                'notes':len(scene.session.chart.notes),'config':ui.config_json(game.config)})
        previous_scene=scene
        scene=ui.step(game,scene,screen)
        if getattr(game,'demo_presentation',False):scene=demo_ui.adapt_scene(scene)
        if playing and isinstance(scene,ui.ResultScene):
            judge=scene.judge
            game.performance.write('ble_play_result',payload={'title':scene.chart.title,'score':judge.score,
                'max_combo':judge.max_combo,'counts':{grade.name:value for grade,value in judge.counts.items()},
                'fallbacks':scene.fallbacks,'hit_log':str(scene.log_path) if scene.log_path else None})
        elif playing and scene is not previous_scene:
            game.performance.write('ble_play_interrupted',payload={'title':previous_scene.session.chart.title})
        # Cover the stable status line with BLE-specific connection information.
        if getattr(game,'demo_presentation',False):demo_ui.draw_connection_footer(screen,game)
        else:draw_ble_status(screen,game)
        begin=time.perf_counter()
        pygame.display.flip()
        presented=host_ms()
        if playing:
            for hit in game.link.last_polled_hits:
                game.performance.write('ble_frame_presented',hit.device_id,hit.generation,
                    hit.host_ms[Align.RECEIVE],{'event_id':hit.event_id,'epoch':hit.sample_epoch,
                    'flip_return_ms':presented,'receive_to_flip_return_ms':presented-hit.host_ms[Align.RECEIVE]})
        elapsed=(time.perf_counter()-begin)*1000
        if elapsed>=20:
            game.performance.write('slow_host_stage',payload={'stage':'display_flip','duration_ms':elapsed})
        clock.tick(120)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--address',help='Right board address; otherwise select exactly one SwingBLE-R')
    parser.add_argument('--dual',action='store_true',help='Connect both hands using independent BLE links')
    parser.add_argument('--left-address',help='Left board address (with --dual)')
    parser.add_argument('--chart',type=Path,help='Start this chart once BLE clock sync is ready')
    parser.add_argument('--practice',action='store_true',help='Use only the ignored local private practice library')
    args=parser.parse_args()
    charts_dir=PRIVATE/'charts' if args.practice else CHARTS
    songs_dir=PRIVATE/'songs' if args.practice else SONGS
    if args.practice:
        charts_dir.mkdir(parents=True,exist_ok=True)
        songs_dir.mkdir(parents=True,exist_ok=True)
    if args.chart and not args.chart.is_file():
        parser.error('--chart file does not exist')
    if args.chart:
        if args.chart.resolve().parent != charts_dir.resolve() or args.chart.suffix.lower() != '.tja':
            parser.error('--chart must be a .tja file in the selected library charts directory')
        try:
            load_chart(args.chart,songs_root=songs_dir)
        except (ValueError,OSError) as exc:
            parser.error(str(exc))
    if args.left_address and not args.dual:
        parser.error('--left-address requires --dual')
    if args.dual and args.address and args.left_address and args.address.casefold()==args.left_address.casefold():
        parser.error('Left and right BLE addresses must differ')
    config_path=DUAL_CONFIG_PATH if args.dual else CONFIG_PATH
    log_dir=DUAL_LOG_DIR if args.dual else LOG_DIR
    if args.practice:
        log_dir=PRIVATE/('logs/dual_game' if args.dual else 'logs/game')
    config_path.parent.mkdir(parents=True,exist_ok=True)
    config=load_ble_config(config_path,seed_path=CONFIG_PATH if args.dual else None)
    ui.init_audio()
    pygame.init()
    screen=pygame.display.set_mode(ui.SIZE)
    caption='太鼓 Taiko v1.3 — BLE 雙手' if args.dual else '太鼓 Taiko v1.3 — BLE 右手'
    pygame.display.set_caption(caption+(' — 私人練習' if args.practice else ''))
    pygame.key.stop_text_input()
    ui.font_path()
    link=DualBLEBoardLink(args.address,args.left_address) if args.dual else BLEBoardLink(args.address)
    game=ui.Game(load_ble_entries(charts_dir,songs_root=songs_dir),config,link,config_path=config_path,log_dir=log_dir)
    game.library_songs=songs_dir
    game.demo_presentation=not args.practice
    game.performance.enabled=True
    game.performance.write('ble_session',payload={'transport':'BLE','hand':'dual' if args.dual else 'right',
        'library':'private_practice' if args.practice else 'demo',
        'upstream_revision':'8745b084e3c65c95034bed719ced43d447dfcaf3',
        'config':ui.config_json(config),'audio':pygame.mixer.get_init(),'clock_model':'min-delay affine'})
    link.start()
    try:
        run(screen,game,auto_chart=args.chart)
    finally:
        link.stop()
        game.performance.close()
        pygame.quit()


if __name__=='__main__':
    main()
