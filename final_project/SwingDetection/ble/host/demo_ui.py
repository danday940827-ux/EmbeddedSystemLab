"""BLE presentation layer. Input, calibration, judging and transport remain upstream."""
from pathlib import Path
import pygame
import taiko_game as ui

BG=(15,20,30)
CARD=(25,33,47)
EDGE=(47,60,79)
MUTED=(156,170,189)
WHITE=(241,246,252)
RED=(245,103,82)
BLUE=(75,192,235)
GREEN=(100,219,168)
AMBER=(246,193,97)
SELECTED=(43,58,79)


def text(surface,value,size,color,pos,width=None,anchor='topleft'):
    value=str(value)
    if width is not None:
        while size>14 and ui.font(size).size(value)[0]>width:size-=1
        if ui.font(size).size(value)[0]>width:
            while value and ui.font(size).size(value+'…')[0]>width:value=value[:-1]
            value+='…'
    return ui.draw_text(surface,value,size,color,pos,anchor)


def panel(surface,rect,color=CARD):
    pygame.draw.rect(surface,color,rect,border_radius=12)
    pygame.draw.rect(surface,EDGE,rect,1,border_radius=12)


def wrapped(surface,value,size,color,x,y,width,lines=2):
    remaining=str(value)
    for line in range(lines):
        prefix=''
        while remaining and ui.font(size).size(prefix+remaining[0])[0]<=width:
            prefix+=remaining[0];remaining=remaining[1:]
        if line==lines-1 and remaining:
            prefix=prefix[:-1]+'…'
        text(surface,prefix,size,color,(x,y+line*(size+7)))
        if not remaining:break


def board_state(board):
    warning=getattr(board,'warning','')
    if board.error:return '連線錯誤',str(board.error),RED
    if not board.connected:
        return '未連線',getattr(board,'connection_notice','') or '等待板子連入',RED
    if warning:return '需確認',warning,AMBER
    if not board.sample_clock_ready:return '對時中','已連線，正在建立時間映射',AMBER
    counters=getattr(board,'last_counters',None)
    if counters and (counters['queue_dropped'] or counters['send_failures']):
        return '已就緒',f'累計丟棄 {counters["queue_dropped"]}／送出失敗 {counters["send_failures"]}',AMBER
    rtt=getattr(board,'latest_rtt_ms',None)
    return '已就緒',('連線正常' if rtt is None else f'同步往返 {rtt:.0f} ms'),GREEN


def board_list(link):
    return getattr(link,'links',(link,))


def draw_header(surface,game,subtitle):
    surface.fill(BG)
    text(surface,'太鼓 TAIKO',38,WHITE,(36,20))
    text(surface,subtitle,17,MUTED,(39,66))
    text(surface,'BLE 雙手' if len(board_list(game.link))==2 else 'BLE 單手',20,BLUE,(ui.W-38,36),anchor='topright')
    boards=board_list(game.link)
    width=(ui.W-72-24*(len(boards)-1))//len(boards)
    for index,board in enumerate(boards):
        x=36+index*(width+24)
        panel(surface,(x,96,width,70))
        state,detail,color=board_state(board)
        name='左手' if board.hand=='left' else '右手'
        pygame.draw.circle(surface,color,(x+22,119),5)
        text(surface,f'{name}  {state}',21,color,(x+38,105),width=width-60)
        text(surface,detail,15,MUTED,(x+38,136),width=width-60)


def draw_connection_footer(surface,game):
    pygame.draw.rect(surface,ui.STATUS_BG,(0,ui.H-ui.STATUS_H,ui.W,ui.STATUS_H))
    boards=board_list(game.link)
    area=ui.W-240
    width=area//len(boards)
    for index,board in enumerate(boards):
        state,detail,color=board_state(board)
        x=16+index*width
        hand='左手' if board.hand=='left' else '右手'
        pygame.draw.circle(surface,color,(x+4,ui.H-38),4)
        text(surface,f'{hand}  {state}',17,color,(x+17,ui.H-49),width=width-26)
        text(surface,detail,14,MUTED,(x+17,ui.H-23),width=width-26)
    text(surface,'計時：'+ui.ALIGN_NAMES[game.config.align],16,MUTED,(ui.W-18,ui.H-38),anchor='topright')


def reset_rows(config):
    default=config.uncalibrated()
    return [('鍵盤',config.key_offset_ms,default.key_offset_ms),
            *[(f'右手・{ui.ALIGN_NAMES[a]}',config.board_offset_ms[a],default.board_offset_ms[a]) for a in ui.Align],
            *[(f'左手・{ui.ALIGN_NAMES[a]}',config.left_board_offset_ms[a],default.left_board_offset_ms[a]) for a in ui.Align],
            ('聲音畫面',config.visual_offset_ms,default.visual_offset_ms)]


def difficulty(entry):
    known={'demo':('入門',GREEN),'ninja2':('普通',BLUE),'ninja2_hard':('困難',AMBER),'ninja2_max':('極限',RED)}
    return known.get(entry.path.stem,('自訂',MUTED))


class SelectScene(ui.SelectScene):
    START=pygame.Rect(36,514,394,64)
    CAL=pygame.Rect(450,514,386,64)
    SYNC=pygame.Rect(856,514,388,64)

    def on_click(self,pos):
        if self.confirming_reset:return self
        for rect,key in [(self.START,pygame.K_RETURN),(self.CAL,pygame.K_c),(self.SYNC,pygame.K_v)]:
            if rect.collidepoint(pos):return self.on_key(key)
        return self

    def frame(self,surface,board_hits):
        game=self.game;entries=game.entries
        draw_header(surface,game,'選擇譜面  /  展示試玩')
        panel(surface,(36,186,558,306))
        panel(surface,(618,186,626,306))
        text(surface,'曲目',19,MUTED,(56,198))
        first=min(max(0,game.selected-3),max(0,len(entries)-4))
        text(surface,f'{game.selected+1 if entries else 0} / {len(entries)}',16,MUTED,(572,202),anchor='topright')
        if not entries:text(surface,'找不到可用譜面',26,AMBER,(58,258),width=510)
        for index,entry in enumerate(entries[first:first+4],first):
            y=234+(index-first)*60
            if index==game.selected:
                pygame.draw.rect(surface,SELECTED,(48,y-4,534,54),border_radius=8)
                pygame.draw.rect(surface,RED,(48,y-4,4,54),border_radius=2)
            name=entry.chart.title if entry.chart else entry.path.name+'（錯誤）'
            if entry.path.stem.startswith('ninja2'):name='忍者冒險 Ninja Adventure'
            text(surface,name,24,WHITE if entry.chart else RED,(66,y),width=405)
            text(surface,entry.path.name,13,MUTED,(67,y+31),width=400)
            label,color=difficulty(entry)
            text(surface,label,16,color,(560,y+16),anchor='midright')
        if entries:
            entry=entries[game.selected]
            if entry.chart is None:
                text(surface,'譜面無法載入',28,RED,(644,214),width=570)
                wrapped(surface,entry.error,19,AMBER,644,276,566,lines=5)
            else:
                chart=entry.chart
                wrapped(surface,chart.title,30,WHITE,644,208,570,lines=2)
                seconds=round(chart.end_ms/1000)
                for x,label,value in [(644,'BPM',f'{chart.bpm:g}'),(840,'音符',len(chart.notes)),(1036,'長度',f'{seconds//60}:{seconds%60:02d}')]:
                    panel(surface,(x,302,180,78),SELECTED)
                    text(surface,label,15,MUTED,(x+14,310))
                    text(surface,value,29,WHITE,(x+14,336),width=152)
                text(surface,'音樂：'+('節拍器' if chart.wave is None else chart.wave.name),18,MUTED,(644,401),width=568)
                if entry.warnings:
                    text(surface,f'{len(entry.warnings)} 處密集音符（間隔小於 80 ms）',18,AMBER,(644,434),width=566)
                else:text(surface,'F / J  咚 DON     D / K  咖 KA',18,MUTED,(644,434),width=566)
        for rect,key,label,color in [(self.START,'Enter / Space','開始遊玩',RED),(self.CAL,'C','打擊延遲校正',BLUE),(self.SYNC,'V','聲音畫面同步',BLUE)]:
            panel(surface,rect)
            text(surface,key,20,color,(rect.x+18,rect.y+19),width=160)
            text(surface,label,21,WHITE,(rect.right-18,rect.y+20),width=200,anchor='topright')
        panel(surface,(36,596,1208,61))
        config=game.config
        settings=(f'計時：{ui.ALIGN_NAMES[config.align]}    鍵盤 {config.key_offset_ms:+.0f} ms    '
                  f'右手 {config.board_offset_ms[config.align]:+.0f} ms    左手 {config.left_board_offset_ms[config.align]:+.0f} ms    '
                  f'聲畫 {config.visual_offset_ms:+.0f} ms')
        text(surface,settings,17,WHITE,(54,603),width=1170)
        text(surface,'↑ ↓ 選曲    Tab 切換計時    R 重置校正    Esc 離開',15,MUTED,(54,632),width=700)
        text(surface,'更換電腦或音訊輸出後，可用 C / V 確認校正',15,MUTED,(1226,632),width=460,anchor='topright')
        if self.confirming_reset:self.draw_reset_question(surface)
        return self

    def draw_reset_question(self,surface):
        shade=pygame.Surface(ui.SIZE,pygame.SRCALPHA);shade.fill((0,0,0,190));surface.blit(shade,(0,0))
        panel(surface,(235,132,810,456))
        text(surface,'還原 BLE 校正值？',32,WHITE,(267,156))
        text(surface,'項目',18,MUTED,(269,218))
        text(surface,'目前 → 預設',18,MUTED,(800,218))
        for index,(label,current,default) in enumerate(reset_rows(self.game.config)):
            y=254+index*35
            text(surface,label,20,WHITE,(269,y),width=440)
            text(surface,f'{current:+.0f} → {default:+.0f} ms',20,AMBER,(800,y),width=200)
        backup=self.game.config_path.with_suffix(self.game.config_path.suffix+'.bak').name
        text(surface,'原值備份：'+backup,16,MUTED,(269,482),width=742)
        text(surface,'Enter 確認還原     Esc 取消',22,WHITE,(269,535))


class ResultScene(ui.ResultScene):
    AGAIN=pygame.Rect(36,514,592,64)
    BACK=pygame.Rect(652,514,592,64)

    def on_click(self,pos):
        if self.AGAIN.collidepoint(pos):return self.on_key(pygame.K_SPACE)
        if self.BACK.collidepoint(pos):return self.on_key(pygame.K_ESCAPE)
        return self

    def frame(self,surface,board_hits):
        draw_header(surface,self.game,'演奏結果  /  本次成績')
        panel(surface,(36,186,592,306));panel(surface,(652,186,592,306))
        text(surface,'SCORE',18,MUTED,(60,205))
        text(surface,f'{self.judge.score:,}',86,ui.GRADE_COLOR[ui.Grade.GOOD],(58,234),width=544)
        wrapped(surface,self.chart.title,23,WHITE,62,347,540,lines=2)
        text(surface,f'最大連擊  {self.judge.max_combo}',31,WHITE,(62,430),width=380)
        text(surface,f'{len(self.chart.notes)} 音符',18,MUTED,(602,445),anchor='topright')
        for index,grade in enumerate(ui.Grade):
            x=676+index*186
            panel(surface,(x,210,166,160),SELECTED)
            text(surface,grade.value,23,ui.GRADE_COLOR[grade],(x+83,226),anchor='midtop')
            text(surface,self.judge.counts[grade],57,WHITE,(x+83,268),width=145,anchor='midtop')
        if self.judge.counts[ui.Grade.GOOD]==len(self.chart.notes) and self.chart.notes:
            text(surface,'全良！',28,GREEN,(680,394))
        elif self.judge.max_combo==len(self.chart.notes) and self.chart.notes:
            text(surface,'全連！',28,BLUE,(680,394))
        else:text(surface,'本次演奏完成',23,MUTED,(680,394))
        if self.fallbacks:
            text(surface,f'{self.fallbacks} 下暫用收到時間判定',18,AMBER,(680,443),width=536)
        elif self.log_path is not None:
            text(surface,'擊打紀錄已保存',18,MUTED,(680,443))
        for rect,key,label in [(self.AGAIN,'Space','再玩一次'),(self.BACK,'Esc','返回選曲')]:
            panel(surface,rect)
            text(surface,key,23,BLUE,(rect.x+22,rect.y+18))
            text(surface,label,24,WHITE,(rect.right-22,rect.y+17),anchor='topright')
        text(surface,'最高分 1,000,000  ·  判定與連擊依現有規則計算',17,MUTED,(38,610),width=1160)
        if self.log_path is not None:
            text(surface,f'紀錄：{self.log_path.parent.name}/{self.log_path.name}',15,MUTED,(38,640),width=1198)
        return self


def adapt_scene(scene):
    if type(scene) is ui.SelectScene:
        result=SelectScene(scene.game)
        result.confirming_reset=scene.confirming_reset
        return result
    if type(scene) is ui.ResultScene:
        return ResultScene(scene.game,scene.chart,scene.judge,scene.log_path,scene.fallbacks)
    return scene
