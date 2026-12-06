from dataclasses import dataclass
from pathlib import Path
import io
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'full'))
sys.path.insert(0, str(HERE.parent))
from qa_tr import read_po as legacy_po
from game_paths import CLASSIC_PATCH, CLASSIC_GAME, WME_GAME

LEGACY = CLASSIC_PATCH
GAME = WME_GAME


@dataclass
class Entry:
    identifier: str
    target: str
    line: int


def read_po(path):
    with path.open(encoding='utf-8', newline='') as stream:
        text = stream.read()
    entries = []
    fields = {}
    active = None
    line_no = 0
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.removeprefix('\ufeff')
        if line.startswith('msgid ') and 'msgstr' in fields:
            entries.append(Entry(fields['msgid'], fields['msgstr'], line_no))
            fields = {}
        if line.startswith(('msgid ', 'msgstr ')):
            active, value = line.split(' ', 1)
            fields[active] = json.loads(value)
            if active == 'msgid':
                line_no = number
        elif line.startswith('"'):
            fields[active] += json.loads(line)
        elif line and not line.startswith('#'):
            raise ValueError(f'Unsupported PO syntax at {path}:{number}')
    if fields:
        entries.append(Entry(fields['msgid'], fields['msgstr'], line_no))
    return entries


def write_po(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='') as stream:
        for entry in entries:
            stream.write('msgid ' + json.dumps(entry.identifier, ensure_ascii=False) + '\n')
            stream.write('msgstr ' + json.dumps(entry.target, ensure_ascii=False) + '\n\n')


def number(stream):
    value = shift = 0
    while True:
        byte = stream.read(1)[0]
        value |= (byte & 127) << shift
        if byte < 128:
            return value
        shift += 7


def encoded_number(value):
    output = bytearray()
    while value > 127:
        output.append((value & 127) | 128)
        value >>= 7
    output.append(value)
    return bytes(output)


def xnb(path):
    data = path.read_bytes()
    assert data[:3] == b'XNB' and not data[5] & 0xC0, (path, data[:10])
    assert struct.unpack_from('<I', data, 6)[0] == len(data)
    stream = io.BytesIO(data[10:])
    readers = []
    for _ in range(number(stream)):
        readers.append(stream.read(number(stream)).decode('utf-8'))
        stream.read(4)
    assert number(stream) == 0
    return data[:6], readers, stream


def texture(path):
    header, readers, stream = xnb(path)
    assert 'Texture2DReader' in readers[number(stream)-1]
    fmt, width, height, mips = struct.unpack('<4i', stream.read(16))
    assert fmt == 0 and mips == 1
    size = struct.unpack('<i', stream.read(4))[0]
    rgba = stream.read(size)
    assert size == width * height * 4 and len(rgba) == size
    return width, height, [bytearray(rgba[i:i+width*4]) for i in range(0, size, width*4)]


def write_texture(path, width, height, rows):
    reader = b'Microsoft.Xna.Framework.Content.Texture2DReader'
    data = b'\x01' + encoded_number(len(reader)) + reader + struct.pack('<i', 0) + b'\x00\x01'
    rgba = b''.join(rows)
    assert len(rgba) == width * height * 4
    data += struct.pack('<5i', 0, width, height, 1, len(rgba)) + rgba
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'XNBd\x05\x00' + struct.pack('<I', len(data)+10) + data)
    assert texture(path) == (width, height, rows)


def profile():
    legacy = {e.identifier:e.target for e in legacy_po(LEGACY/'Languages/tr.po')[2] if e.identifier}
    counts = {}
    missing = []
    for path in sorted((GAME/'gamedata/loc/es').rglob('*.po')):
        entries = read_po(path)
        section = path.relative_to(GAME/'gamedata/loc/es').as_posix()
        reuse = 0
        for entry in entries:
            text = entry.identifier.partition('=')[2] if '=' in entry.identifier and not entry.identifier.startswith(('@','$')) else entry.identifier
            if text in legacy:
                reuse += 1
            else:
                missing.append((section, entry.line, entry.identifier, text))
        counts[section] = (len(entries), reuse)
    HERE.mkdir(exist_ok=True)
    import csv
    with (HERE/'missing.tsv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, delimiter='\t')
        writer.writerow(('file','line','identifier','English'))
        writer.writerows(missing)
    (HERE/'profile.json').write_text(json.dumps(counts, indent=2)+'\n', encoding='utf-8')
    print('Total',sum(v[0] for v in counts.values()), 'reusable',sum(v[1] for v in counts.values()),'missing',len(missing))
    for name, stats in counts.items():
        if not name.startswith('maps/'):
            print(name, stats)


if __name__ == '__main__':
    profile()
