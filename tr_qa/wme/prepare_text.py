from collections import defaultdict
import csv
import json
import re

from wme_tools import HERE, GAME, LEGACY, legacy_po, read_po

LEGACY_ENTRIES = [e for e in legacy_po(LEGACY/'Languages/tr.po')[2] if e.identifier]
EXACT = {e.identifier:e.target for e in LEGACY_ENTRIES}
NORMALIZED = defaultdict(set)
for entry in LEGACY_ENTRIES:
    NORMALIZED[re.sub(r'\s+', '', entry.identifier)].add(entry.target)


def source_text(identifier):
    return identifier.partition('=')[2] if '=' in identifier and not identifier.startswith(('@', '$')) else identifier


def reuse(text):
    if text in EXACT:
        return EXACT[text], 'aynı kaynak'
    candidates = NORMALIZED.get(re.sub(r'\s+', '', text), set())
    if len(candidates) == 1:
        return next(iter(candidates)), 'yalnız kaynak boşlukları farklı'
    if text.startswith('["'):
        choices = json.loads(text)
        targets = [reuse(choice)[0] for choice in choices]
        if all(target is not None for target in targets):
            return json.dumps(targets, ensure_ascii=False), 'seçenekler tek tek eşleşti'
    return None, ''


def main():
    reused, missing = [], []
    for path in sorted((GAME/'gamedata/loc/es').rglob('*.po')):
        relative = path.relative_to(GAME/'gamedata/loc/es').as_posix()
        for entry in read_po(path):
            english = source_text(entry.identifier)
            target, reason = reuse(english)
            if target is None:
                missing.append((relative, entry.line, entry.identifier, english))
            else:
                reused.append((relative, entry.line, entry.identifier, target, reason))
    for name, rows, headers in (
        ('reused.tsv', reused, ('file','line','identifier','Turkish','reason')),
        ('untranslated.tsv', missing, ('file','line','identifier','English')),
    ):
        with (HERE/name).open('w', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream, delimiter='\t')
            writer.writerow(headers)
            writer.writerows(rows)
    unique = list(dict.fromkeys(row[3] for row in missing))
    with (HERE/'unique.tsv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, delimiter='\t')
        writer.writerow(('index','English'))
        writer.writerows(enumerate(unique))
    print('Reused', len(reused), 'remaining', len(missing), 'unique', len(unique))


if __name__ == '__main__':
    main()
