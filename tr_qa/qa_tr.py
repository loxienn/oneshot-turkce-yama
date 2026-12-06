"""OneShot Türkçe kataloğunu denetle."""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import argparse
import csv
import hashlib
import json
import re
import struct
import unicodedata

QA = Path(__file__).resolve().parent
from game_paths import CLASSIC_GAME, CLASSIC_PATCH
GAME = CLASSIC_GAME
CHUNK = 300
TR = 'Languages/tr.po'
INTERNAL = 'Languages/internal/tr.po'
PROTECTED_FONTS = ('TerminusTTF-Bold.ttf', 'wqy-microhei.ttf')
ASCII_FOLD = str.maketrans('ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')
TR_FOLD = str.maketrans('ABCÇDEFGĞHIİJKLMNOÖPQRSŞTUÜVWXYZÂÎÛ',
                        'abcçdefgğhıijklmnoöpqrsştuüvwxyzâîû')
MARKUP = re.compile(r'\\@[A-Za-z0-9_]+|\\(?:[cvn]\[\d+\]|[nlpr.!|><^{}$@\\])|'
                    r'%\{[^}]+\}|%(?:\d+\$)?[dsc]|\{[A-Za-z_][A-Za-z0-9_]*\}')
PREFIX = re.compile(r'^\s*@([A-Za-z0-9_]+)(?=\s|$)')
NUMBERS = re.compile(r'[0-9]+')
DYNAMIC_SUFFIX = re.compile(r"""(?:\\[p]|\\[nv]\[[0-9]+\]|%\{[^}]+\}|\{\w+\})['’][A-Za-zÇĞİÖŞÜçğıöşü]""")
SUSPECT = set('icin degil simdi cunku dunya gunes cok sey lutfen uzgunum buyuk kucuk gordu gordum dunya corak topraklarinda birsey hersey gunluk asansor gorunuyor nasilsa ihtiyacin inanclari evcillestirme hazir konusuyor gosterir eyvahki'.translate(ASCII_FOLD).split())
MOJIBAKE = re.compile(r'Ã|Ä±|Å|\ufffd|Ä[Ğğ°Ÿ]|Ã[\u0080-\u00bf]')
POT_EXEMPT = {'POT_VERSION', 'NAME_SWEARS', 'NAME_NIKOS', 'NAMES_LIKE_NIKO',
              'NAMES_LIKE_MOMDAD', 'NAMES_GROSS'}
IDENTITIES = {
    'AAAH!': 'Çığlık',
    'Ooo...': 'Ünlem',
    'Magpie?': 'Özel ad',
    'Ah...': 'Ünlem',
    'Ah,': 'Ünlem',
    'AAAAAAAAAAAAAAAAAAA!': 'Çığlık',
    'Robot...': 'Ortak sözcük',
    'Hey!': 'Ünlem',
    'Haha!': 'Gülme',
    '...': 'Sessizlik',
    'F1': 'Tuş etiketi',
    'Shift': 'Tuş etiketi',
    'L': 'Tuş etiketi',
    'R': 'Tuş etiketi',
}
LEGACY = (
    (r'\bportal\w*\b', r'\bportals?\b', 'geçit'),
    (r'\b(?:barrens|çorak araz\w*|corak araz\w*)\b', r'\b(?:the )?barrens\b', 'Çorak Topraklar'),
    (r'\bglen(?:\b|bot\b)', r'\bglen\b', 'Vadi'),
    (r'\b(?:the refuge|mülteci(?:ler)?)\b', r'\bthe refuge\b', 'Sığınak'),
    (r'\b(?:kehanet bot\w*|prophetbot)\b', r'\bprophetbot\b', 'Kehanet Robotu'),
    (r'\bbatarya\w*\b', r'\b(?:battery|batteries)\b', 'pil'),
    (r'\blens(?:ler|li|i|e|in|ini|ler[iı])?\b', r'\blens(?:es)?\b', 'mercek'),
    (r'\bkutsal (?:mezarl\w*|mek[âa]n\w*|alan\w*)\b', r'\bsacred grounds\b', 'kutsal topraklar'),
    (r'\blamplighter\b', r'\blamplighter\b', 'Fenerci'),
    (r'\bmadalyon\w*\b', r'\bamber\b', 'kehribar'),
)

@dataclass
class Entry:
    line: int
    target_start: int
    target_end: int
    identifier: str
    target: str
    context: str
    comments: tuple

    @property
    def key(self):
        return self.context, self.identifier

def read(path):
    with open(path, encoding='utf-8', newline='') as stream:
        text = stream.read()
    return text, text.splitlines(keepends=True)

def write(path, text):
    with open(path, 'w', encoding='utf-8', newline='') as stream:
        stream.write(text)

def baseline():
    name = read(QA / 'baseline.txt')[0].strip()
    location = QA / name
    if location.resolve() != location or location.parent != QA / 'backup':
        raise ValueError('Yedek yolu beklenenden farklı')
    return location

def read_po(path):
    text, lines = read(path)
    records = []
    fields = {}
    field = None
    comments = []
    line_id = None
    target_start = None
    target_end = None
    for n, raw in enumerate(lines + [''], 1):
        line = raw.rstrip('\r\n')
        if n == 1:
            line = line.removeprefix('\ufeff')
        if not line.strip() or line.startswith('#'):
            if 'msgstr' in fields:
                records.append(Entry(line_id, target_start, target_end,
                                     fields['msgid'], fields['msgstr'], fields.get('msgctxt', ''),
                                     tuple(comments)))
                fields, field, comments = {}, None, []
            if line.startswith('#'):
                comments.append(line)
            continue
        if line.startswith('"'):
            if not field:
                raise ValueError(f'{path}:{n}: Boş PO alanı')
            fields[field] += json.loads(line)
            if field == 'msgstr':
                target_end = n
            continue
        field, value = line.split(' ', 1)
        if field not in ('msgctxt', 'msgid', 'msgstr') or field in fields:
            raise ValueError(f'{path}:{n}: PO alanı: {field}')
        fields[field] = json.loads(value)
        if field == 'msgid':
            line_id = n
        elif field == 'msgstr':
            target_start = target_end = n
    return text, lines, records

def target_skeleton(lines, entries):
    removed = {n for e in entries if e.identifier for n in range(e.target_start, e.target_end+1)}
    return ''.join(raw for n, raw in enumerate(lines, 1) if n not in removed)

def eol_shape(text):
    return (text.startswith('\ufeff'), bool(re.search(r'(?<!\r)\n', text)),
            '\r\n' in text, bool(re.search(r'\r(?!\n)', text)), text.endswith(('\n', '\r')))

def visible(text):
    return MARKUP.sub('', PREFIX.sub('', text, count=1))

def markup(text):
    start = PREFIX.match(text)
    tags = (start[1] if start else None, text.startswith('$'))
    return tags, MARKUP.findall(text), text.count('\n')

def source_numbers(text):
    return NUMBERS.findall(visible(text))

class Font:
    def __init__(self, path):
        self.data = path.read_bytes()
        raw = self.data
        table = next(self.u32(p+8) for p in range(12, 12+16*self.u16(4), 16)
                     if raw[p:p+4] == b'cmap')
        self.unicode = [
            table + self.u32(p+4)
            for p in range(table+4, table+4+8*self.u16(table+2), 8)
            if self.u16(p) == 0 or (self.u16(p) == 3 and self.u16(p+2) in (1, 10))
        ]

    def u16(self, offset):
        return struct.unpack_from('>H', self.data, offset)[0]

    def u32(self, offset):
        return struct.unpack_from('>I', self.data, offset)[0]

    def glyph(self, offset, cp):
        fmt = self.u16(offset)
        if fmt == 4 and cp <= 65535:
            n = self.u16(offset+6)//2
            end = offset+14
            start = end+n*2+2
            delta = start+n*2
            ranges = delta+n*2
            for i in range(0, n*2, 2):
                if self.u16(start+i) <= cp <= self.u16(end+i):
                    ro = self.u16(ranges+i)
                    if not ro:
                        return (cp+self.u16(delta+i)) & 65535
                    val = self.u16(ranges+i+ro+2*(cp-self.u16(start+i)))
                    return val and (val+self.u16(delta+i)) & 65535
        if fmt in (12, 13):
            for i in range(offset+16, offset+16+self.u32(offset+12)*12, 12):
                lo, hi, base = struct.unpack_from('>III', self.data, i)
                if lo <= cp <= hi:
                    return base + (cp-lo if fmt == 12 else 0)
        return 0

    @lru_cache(maxsize=None)
    def has(self, char):
        return any(self.glyph(off, ord(char)) for off in self.unicode)

def word_forms(text):
    return re.findall(r"[A-Za-zÇĞİÖŞÜçğıöşüÂâÎîÛû]+", text)

def glyph_ignored(char):
    return char.isspace() or unicodedata.category(char) in ('Cc', 'Cf')

def identity_reason(entry):
    s = visible(entry.identifier).strip(' []<>.$')
    if not re.search('[A-Za-zÇĞİÖŞÜçğıöşü]', s):
        return 'Sayı, noktalama veya sessizlik'
    return next((reason for key, reason in IDENTITIES.items() if key.strip(' []<>.$') == s), None)

def split_lengths(text):
    indicators = re.split(r'\\n(?!\[\d+\])|\r?\n', text)
    lengths = [len(visible(part).strip()) for part in indicators]
    return max(lengths, default=0)

@lru_cache(maxsize=1)
def references():
    work = {}
    for language in ('es', 'fr', 'ru'):
        for item in read_po(GAME/'Languages'/f'{language}.po')[2]:
            if item.identifier and item.target:
                work.setdefault(item.key, {})[language] = split_lengths(item.target)
    return work

def read_glossary():
    with open(QA/'glossary.tsv', encoding='utf-8', newline='') as stream:
        return {row['İngilizce']: row['Türkçe'] for row in csv.DictReader(stream, delimiter='\t')
                if row['karar'] == 'çevrilir'}

def entry_flags(entry, fonts, terms, length_refs):
    a, b = entry.identifier, entry.target
    if not a:
        return []
    flags = []
    if not b.strip():
        flags.append(('boş', 'Görünen metin boş'))
    if a == b and not identity_reason(entry):
        flags.append(('aynen', a))
    if a not in POT_EXEMPT:
        if markup(a) != markup(b):
            flags.append(('komut', f'{markup(a)!r} ≠ {markup(b)!r}'))
        if Counter(source_numbers(a)) != Counter(source_numbers(b)):
            flags.append(('rakam', f'{source_numbers(a)} ≠ {source_numbers(b)}'))
        if DYNAMIC_SUFFIX.search(b):
            flags.append(('ad_eki', 'Değişkene ek bitişik'))
        text = visible(b)
        bad = sorted({w for w in word_forms(text) if w.translate(ASCII_FOLD) in SUSPECT or w in ('nasil', 'Nasil', 'yardim', 'Yardim')})
        if bad:
            flags.append(('ascii', ', '.join(bad)))
        source_text = visible(a)
        caps = re.findall(r'[A-Za-z]', source_text)
        if len(caps) > 3 and source_text.isupper():
            if not text.isupper() and not re.search(r'[A-Za-z0-9]+-[A-Z0-9]+', source_text):
                flags.append(('büyük_harf', 'Kaynak tamamen büyük harfli'))
            elif re.search(r'\b(?:ICI[NM]|BIR|DEGIL|SIMDI|CUNKU|IYI|GUNES|YUKLE|IPTAL|GIRIS|CIKIS|ISIK|SEHIR|KISI|IHLAL|ISLEM|DIYOR|BILGI|VERI|SECILDI|SECIM|TESPIT|ISTIYORUM)\b', text):
                flags.append(('büyük_harf', 'İ/I veya başka Türkçe karakter şüphesi'))
        if a in terms and b != terms[a]:
            flags.append(('sözlük', f'{a} → {terms[a]}'))
        source_fold = a.translate(ASCII_FOLD)
        target_fold = b.translate(TR_FOLD)
        for pattern, origin, preferred in LEGACY:
            if re.search(origin, source_fold) and re.search(pattern, target_fold):
                flags.append(('sözlük', preferred))
    if MOJIBAKE.search(b) or re.search(r'(?<!\\)#(?=[{@$])', b):
        flags.append(('kodlama', 'Mojibake veya Ruby dize açılımı'))
    if unicodedata.normalize('NFC', b) != b:
        flags.append(('kodlama', 'NFC dışı metin'))
    missing = {c for c in b if not glyph_ignored(c) and not all(f.has(c) for f in fonts)}
    if missing:
        flags.append(('font', ', '.join(f'U+{ord(c):04X} {c}' for c in sorted(missing))))
    if length_refs and a not in POT_EXEMPT and not identity_reason(entry):
        tr_len = split_lengths(b)
        cap = max(length_refs.values())
        if tr_len > cap:
            flags.append(('uzunluk', f'TR {tr_len}, {length_refs}, üst sınır {cap}'))
    return flags

def audit(path=None, chunk=None, report=None):
    original = baseline()
    fonts = [Font(GAME/'Fonts'/name) for name in PROTECTED_FONTS]
    issues = []
    stats = Counter()
    terms = read_glossary()
    refs = references()
    steam_additions=QA/'migration/classic_steam_additions.json'
    approved=json.loads(steam_additions.read_text(encoding='utf-8')) if steam_additions.exists() else []
    for row in approved:
        if row['English']==row['Turkish']:
            IDENTITIES.setdefault(visible(row['English']).strip(' []<>.$'),row['reason'])
    for relative in (TR, INTERNAL):
        candidate = path if relative == TR and path else CLASSIC_PATCH/relative
        old_text, old_lines, old = read_po(original/relative)
        text, lines, entries = read_po(candidate)
        label = candidate.relative_to(QA.parent) if candidate.is_relative_to(QA.parent) else relative
        if eol_shape(old_text) != eol_shape(text):
            issues.append((label, 1, 'kodlama', 'BOM veya satır sonu değişti'))
        expected_keys=[e.key for e in old]
        archive_catalog=candidate==CLASSIC_PATCH/TR and relative==TR
        if archive_catalog and approved:
            old_keys=set(expected_keys)
            expected_keys.extend(e.key for e in read_po(GAME/'Languages/es.po')[2]
                                 if e.key not in old_keys and e.identifier!='es')
        if expected_keys != [e.key for e in entries]:
            issues.append((label, 1, 'sıra', 'Anahtar ve bağlam dizisi değişti'))
        original_skeleton=target_skeleton(old_lines,old)
        skeleton=target_skeleton(lines,entries)
        structure_ok=skeleton.startswith(original_skeleton) if archive_catalog and approved else skeleton==original_skeleton
        if not structure_ok:
            issues.append((label, 1, 'başlık', 'Yedekteki başlık, yorum, yerleşim veya anahtar değişti'))
        stats['girdi'] += len(entries)
        stats['boş_başlık'] += sum(not e.identifier and not e.target for e in entries)
        stats['ham_aynı'] += sum(e.identifier == e.target and bool(e.identifier) for e in entries)
        for index, entry in enumerate(entries):
            if relative == TR and chunk is not None and index//CHUNK+1 != chunk:
                continue
            if relative == INTERNAL and chunk is not None:
                continue
            for code, detail in entry_flags(entry, fonts, terms, refs.get(entry.key) if relative == TR else None):
                issues.append((label, entry.line, code, detail))
    if report:
        with open(report, 'w', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream, delimiter='\t')
            writer.writerow(['dosya', 'satır', 'kontrol', 'ayrıntı'])
            writer.writerows(issues)
    return stats, issues

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog', type=Path)
    parser.add_argument('--chunk', type=int)
    parser.add_argument('--report', type=Path, default=QA/'qa_issues.tsv')
    parser.add_argument('--strict', action='store_true')
    args = parser.parse_args()
    stats, issues = audit(args.catalog, args.chunk, args.report)
    codes = Counter(row[2] for row in issues)
    print(dict(stats))
    print(dict(sorted(codes.items())))
    blocking = {'kodlama', 'komut', 'rakam', 'sıra', 'başlık', 'font', 'sözlük', 'boş', 'aynen', 'ad_eki'}
    if args.strict and any(codes[cat] for cat in blocking):
        raise SystemExit(1)

if __name__ == '__main__':
    main()
