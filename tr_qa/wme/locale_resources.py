import json
import re
from wme_tools import HERE, GAME, texture
from wme_fonts import read_font

def check(stage):
    def resolve(relative):
        local=stage/relative
        return local if local.is_file() else GAME/relative
    metadata=resolve('gamedata/loc/language_metadata.json').read_text(encoding='utf-8')
    metadata=json.loads(re.sub(r',(\s*[}\]])',r'\1',metadata))
    issues=[]
    for language in metadata['languages']:
        code=language['lang_code']
        badge='content/the_world_machine/languages/'+code+'.xnb'
        badge_path=stage/badge if code=='tr' else resolve(badge)
        if not badge_path.is_file():
            issues.append((badge,'missing language-menu image'))
        elif texture(badge_path)[:2]!=(120,32):
            issues.append((badge,'wrong language-menu image dimensions'))
        for key in ('font_os','font_game','font_game_small'):
            relative='content/'+language[key]+'.xnb'
            font_path=stage/relative if code=='tr' else resolve(relative)
            if not font_path.is_file():
                issues.append((relative,'missing configured font'))
            elif code=='tr':
                glyphs=read_font(font_path)[2]
                if set('çÇğĞıİöÖşŞüÜ')-set(glyphs):
                    issues.append((relative,'missing Turkish font glyphs'))
    return issues

if __name__=='__main__':
    issues=check(HERE/'stage')
    print(json.dumps({'locale_resource_errors':issues},ensure_ascii=False))
    raise SystemExit(bool(issues))
