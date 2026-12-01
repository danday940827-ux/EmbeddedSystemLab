"""Persist only board-acknowledged signs. Never infer them from a plot."""
import json
from pathlib import Path

SCHEMA = 'fixed_grip_direction_v1'


def load_profile(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None
    if not isinstance(data, dict) or data.get('schema') != SCHEMA:
        raise ValueError('方向設定檔格式不符，請重新校正')
    signs = data.get('signs')
    if not isinstance(signs, list) or len(signs) != 2 or any(type(v) is not int or v not in (-1,0,1) for v in signs):
        raise ValueError('方向設定檔數值無效，請重新校正')
    return tuple(signs)


def save_profile(path, signs):
    if len(signs) != 2 or any(type(v) is not int or v not in (-1,0,1) for v in signs):
        raise ValueError('Invalid direction signs')
    path = Path(path)
    temp = path.with_suffix(path.suffix+'.tmp')
    data = dict(schema=SCHEMA, signs=list(signs), axes='DON:Z, KA:Y',
                grip='right hand, board face up, USB left',
                source='Acknowledged by board; no automatic physical orientation inference')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)
