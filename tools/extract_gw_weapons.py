"""Extract weapon profiles from the text layer of the registered GW PDFs."""
import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
PREFIX = {'nemesis-claw': 'night lord ', 'plague-marines': 'plague marine ',
          'exaction-squad': 'arbites ', 'legionaries': 'legionary '}
EXCEPTIONS = {'malginant-plaguecaster': 'malignant plaguecaster',
              'cyber-mastiff': 'r vr cyber mastiff'}


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def title(slug, art):
    role = art.removeprefix('fullbody-')
    return EXCEPTIONS.get(role, PREFIX.get(slug, '') + role.replace('-', ' '))


def cards(page, titles):
    # Keep original baselines: PDF storage order interleaves cards on a page.
    spans = []
    for block in page.get_text('dict', flags=0)['blocks']:
        for line in block['lines']:
            parts = line['spans']
            text = ''.join(s['text'] for s in parts).strip()
            if text:
                first = next(s for s in parts if s['text'].strip())
                x, y = first['origin']
                spans.append((x, round(y, 1), text, first['font']))
    for nx, hy, text, _ in spans:
        if text != 'NAME':
            continue
        header = {t: x for x, y, t, _ in spans if abs(y-hy) < 0.5 and nx <= x < nx+200}
        if 'WR' not in header or ' '.join(header).split() != ['NAME', 'ATK', 'HIT', 'DMG', 'WR']:
            continue
        names = [titles[t.lower().replace('-', ' ')] for x, y, t, _ in spans
                 if nx-40 <= x <= nx and 15 < hy-y < 30 and t.lower().replace('-', ' ') in titles]
        if len(names) != 1:
            continue  # Equipment tables do not have an operative title above them.
        lines = defaultdict(list)
        for x, y, t, font in spans:
            if hy < y < hy+180 and nx-15 <= x < nx+310:
                lines[y].append((x, t, font))
        rows = []
        previous = hy
        for y, line in sorted(lines.items()):
            if y - previous > 16:
                break
            previous = y
            cells = sorted(line)
            if not any('Demi' in f for _, _, f in cells):
                break
            # Wrapped names and WR cells can continue on a separate baseline.
            values = [t for _, t, _ in cells]
            if len(cells) == 1 and rows and abs(cells[0][0]-header['WR']) < 4:
                rows[-1]['rules'] += ' ' + values[0]
                continue
            if len(values) == 1 and rows and (':' in values[0] or values[0] == 'RULES CONTINUE ON OTHER SIDE'):
                break  # Start of ability text beneath the weapon table.
            # Some long names extend to ATK and MuPDF joins both cells.
            if len(values) == 4 and re.fullmatch(r'\d+\+', values[1]):
                values = values[0].rsplit(' ', 1) + values[1:]
            if (len(values) != 5 or not re.fullmatch(r'\d+', values[1])
                    or not re.fullmatch(r'\d+\+', values[2])
                    or not re.fullmatch(r'\d+/\d+', values[3])):
                raise ValueError(f'Page {page.number+1} {names[0]} y={y}: {values}')
            rows.append(dict(zip(('name', 'atk', 'hit', 'dmg', 'rules'), values)))
        if not rows:
            raise ValueError(f'Empty table on page {page.number+1}: {names[0]}')
        card = {'page': page.number+1, 'rows': rows}
        stats = {}
        for label, pattern in [('APL', r'[0-9]+'), ('MOVE', r'[0-9]+"'),
                               ('SAVE', r'[0-9]+\+'), ('WOUNDS', r'[0-9]+')]:
            anchors = [(x, y) for x, y, t, _ in spans if t == label and 27 < hy-y < 32
                       and nx+180 < x < nx+300]
            if len(anchors) != 1:
                break
            lx, ly = anchors[0]
            pieces = sorted((x, t) for x, y, t, _ in spans
                            if lx <= x < lx+20 and 11 < y-ly < 18)
            value = ''.join(t for _, t in pieces)
            if not re.fullmatch(pattern, value):
                break
            stats[label.lower()] = value
        if len(stats) == 4:
            card['stats'] = stats
        yield names[0], card


def extract(slug, cfg, pdf_dir):
    pdf = pdf_dir / cfg['en_pdf']
    dest = ROOT / 'data/teams' / slug
    names = [op['name'] for op in load(dest / 'team.json')['sections']['operatives']['items']]
    titles = {title(slug, cfg['operatives'][name]): name for name in names}
    if len(titles) != len(names):
        raise ValueError(f'{slug}: duplicate operative mapping')
    ops = {}
    with pymupdf.open(pdf) as doc:
        for page in doc:
            for name, card in cards(page, titles):
                if name in ops:
                    raise ValueError(f'{slug}: ambiguous card for {name}')
                ops[name] = card
    if set(names) != set(ops):
        raise ValueError(f'{slug}: missing {set(names)-set(ops)}')
    result = {'pdf': pdf.name, 'sha256': hashlib.sha256(pdf.read_bytes()).hexdigest(),
              'operatives': {name: ops[name] for name in names}}
    output = dest / 'gw-weapons.json'
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(f'{slug}: {len(ops)}/{len(names)} operatives, {sum(len(c["rows"]) for c in ops.values())} rows')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--team', help='Extract one registered team slug')
    args = parser.parse_args()
    mapping = load(ROOT / 'config/art-map.json')
    pdf_dir = Path(load(ROOT / 'config/paths.local.json')['en_team_dir'])
    for entry in load(ROOT / 'config/site-teams.json')['teams']:
        slug = entry['slug']
        if args.team is None or slug == args.team:
            extract(slug, mapping[slug], pdf_dir)
