"""Validate the editable chart library without opening audio, Bluetooth or a window."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / 'host'))
sys.path.insert(0, str(ROOT / 'upstream_game'))

from chart_library import CHARTS, SONGS, PRIVATE, load_chart


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', nargs='?', type=Path)
    parser.add_argument('--practice',action='store_true',help='Validate only the local private library')
    parser.add_argument('--strict', action='store_true', help='Treat spacing/OFFSET warnings as failures')
    args = parser.parse_args()
    if args.practice and args.directory:
        parser.error('--practice cannot be combined with a custom directory')
    songs_root=None if args.directory else (PRIVATE/'songs' if args.practice else SONGS)
    args.directory=args.directory or (PRIVATE/'charts' if args.practice else CHARTS)
    files = sorted(args.directory.glob('*.tja'))
    if not files:
        print(f'ERROR: no .tja files in {args.directory}')
        return 1
    errors = warnings = 0
    for path in files:
        try:
            chart, notices = load_chart(path,songs_root=songs_root)
        except (ValueError, OSError) as exc:
            errors += 1
            print(f'ERROR {path.name}: {exc}')
            continue
        gaps = [b.t_ms-a.t_ms for a, b in zip(chart.notes, chart.notes[1:])]
        minimum = f'{min(gaps):g} ms' if gaps else 'n/a'
        print(f'OK {path.name}: {chart.title} | BPM {chart.bpm:g} | {len(chart.notes)} notes | min gap {minimum}')
        for notice in notices:
            warnings += 1
            print(f'  WARNING: {notice}')
    print(f'{len(files)} charts, {errors} errors, {warnings} warnings')
    return int(bool(errors or (args.strict and warnings)))


if __name__ == '__main__':
    sys.exit(main())
