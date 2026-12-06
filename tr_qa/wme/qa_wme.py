from collections import Counter
import csv
import json
import re
import sys
from wme_tools import HERE, GAME, Entry, read_po, texture
from prepare_text import source_text
from wme_fonts import read_font
from locale_resources import check as check_locale_resources
sys.path.insert(0,str(HERE.parent))
from qa_tr import LEGACY as TERM_RULES, ASCII_FOLD, TR_FOLD

STAGE=HERE/'stage'
TOKEN=re.compile(r'\\@[A-Za-z0-9_]+|\\[cvn]\[\d+\]|\\[A-Za-z]|\\[.!|><^{}$@\\]|@[A-Z][A-Z0-9_]*|\{[^{}]+\}')

def tokens(text):
    return Counter(TOKEN.findall(text))

def main():
    issues=[]; identities=[]; length=[]; count=0
    issues.extend((path,0,'locale asset',reason,'') for path,reason in check_locale_resources(STAGE))
    fontsets=[set(read_font(STAGE/'content'/f'{f}.xnb')[2]) for f in ('terminus','terminus_doc')]
    extra={}
    with (HERE/'additional_sources.tsv').open(encoding='utf-8',newline='') as stream:
        for row in csv.DictReader(stream,delimiter='\t'):
            extra.setdefault(row['catalog'],[]).append(Entry(row['English'],row['English'],0))
    for staged in sorted((STAGE/'gamedata/loc/tr').rglob('*.po')):
        relative=staged.relative_to(STAGE/'gamedata/loc/tr')
        source=(GAME/'gamedata/loc/en'/relative) if relative.as_posix()=='twm/twm_strs.po' else (GAME/'gamedata/loc/es'/relative)
        target=read_po(staged)
        original=(read_po(source) if source.exists() else [])+extra.get(relative.as_posix(),[])
        if [e.identifier for e in original]!=[e.identifier for e in target]:
            issues.append((str(relative),0,'keys/order','',''))
        enfile=GAME/'gamedata/loc/en'/relative
        english={e.identifier:e.target for e in read_po(enfile)} if enfile.exists() else {}
        refs={e.identifier:len(e.target) for e in original}
        for language in ('fr','ru'):
            reference=GAME/'gamedata/loc'/language/relative
            if reference.exists():
                for e in read_po(reference):
                    refs[e.identifier]=max(refs.get(e.identifier,0),len(e.target))
        for entry in target:
            count+=1
            src=english.get(entry.identifier,source_text(entry.identifier))
            tr=entry.target
            tags=re.match(r'^(@[a-z0-9_]+|\$)',src)
            if tags and not tr.startswith(tags[0]):
                issues.append((str(relative),entry.line,'speaker',src,tr))
            for match in re.finditer(r'\\@[A-Za-z0-9_]+',tr):
                if match.end()<len(tr) and not tr[match.end()].isspace():
                    issues.append((str(relative),entry.line,'portrait delimiter',src,tr))
            if re.search(r'\\p (?:da|de|mi\w*|mı\w*|mu\w*|mü\w*)(?:[ .,!?:;]|$)',tr):
                issues.append((str(relative),entry.line,'unknown-name vowel harmony',src,tr))
            if tokens(src)!=tokens(tr):
                issues.append((str(relative),entry.line,'tokens',src,tr))
            # Rowbot'un bozuk konuşmasında rakamlar harf yerine geçiyor.
            if not src.startswith('@rowbot [`') and Counter(re.findall(r'\d+',TOKEN.sub('',src)))!=Counter(re.findall(r'\d+',TOKEN.sub('',tr))):
                issues.append((str(relative),entry.line,'numbers',src,tr))
            if tr.count(r'\n')!=src.count(r'\n'):
                issues.append((str(relative),entry.line,'dialogue newline',src,tr))
            if not tr and src:
                issues.append((str(relative),entry.line,'empty',src,tr))
            if re.search(r'Ã|Ä±|Å|\ufffd',tr):
                issues.append((str(relative),entry.line,'encoding',src,tr))
            for bad,english_pattern,preferred in TERM_RULES:
                if re.search(english_pattern,src.translate(ASCII_FOLD)) and re.search(bad,tr.translate(TR_FOLD)):
                    issues.append((str(relative),entry.line,'glossary '+preferred,src,tr))
            if re.search(r'pancakes?',src,re.I) and re.search(r'pankek',tr.translate(TR_FOLD)):
                issues.append((str(relative),entry.line,'glossary krep',src,tr))
            if re.search(r'tam(?:ing|ed|e)',src,re.I) and re.search(r'ehlileş',tr.translate(TR_FOLD)):
                issues.append((str(relative),entry.line,'glossary evcilleşme',src,tr))
            if src.startswith('["'):
                if len(json.loads(src))!=len(json.loads(tr)):
                    issues.append((str(relative),entry.line,'choice count',src,tr))
            missing=(set(tr)-set('\r\n\t'))-fontsets[0] | (set(tr)-set('\r\n\t'))-fontsets[1]
            if missing:
                issues.append((str(relative),entry.line,'font '+repr(missing),src,tr))
            if tr==src:
                identities.append((str(relative),entry.line,src))
            if len(tr)>max(refs.get(entry.identifier,0),len(src)):
                length.append((str(relative),entry.line,len(tr),max(refs.get(entry.identifier,0),len(src)),src,tr))
    for name,rows,headers in (
        ('qa_issues.tsv',issues,('file','line','issue','English','Turkish')),
        ('identities.tsv',identities,('file','line','text')),
        ('length_flags.tsv',length,('file','line','TR length','reference length','English','Turkish')),
    ):
        with (HERE/name).open('w',encoding='utf-8',newline='') as stream:
            writer=csv.writer(stream,delimiter='\t');writer.writerow(headers);writer.writerows(rows)
    result={'entries':count,'errors':len(issues),'error_types':dict(Counter(i[2] for i in issues)),
            'identical_entries':len(identities),'length_comparisons_for_review':len(length)}
    (HERE/'qa_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))
    for row in issues[:30]:
        print(json.dumps(row,ensure_ascii=False))
    return len(issues)

if __name__=='__main__':
    sys.exit(bool(main()))
