import shutil
from wme_tools import HERE, GAME, texture, write_texture
from raster import png

BOOT_ART = ('content/the_world_machine/felix.xnb', 'content/the_world_machine/logo_full.xnb')

def title_strokes(original):
    def extract(left,right):
        return {(x-left,y) for x in range(left,right) for y in range(272,321)
                if min(original[y][x*4:x*4+2]) >= 170}

    def rect(left,top,right,bottom):
        return {(x,y) for x in range(left,right) for y in range(top,bottom)}

    glyphs = {c:extract(a,b) for c,a,b in (
        ('M',365,407),('a',412,443),('i',513,520),('n',525,556),('e',139,169))}
    # “a”nın sağ alt ucunu tamamla. Bitişikteki “c” x=448'de başlıyor.
    glyphs['a'] |= rect(30,315,36,321)
    u = {(30-x,611-y) for x,y in glyphs['n']}
    glyphs['ü'] = u | rect(6,280,12,286) | rect(19,280,25,286)
    glyphs['y'] = u | rect(24,320,30,327) | rect(5,327,25,333)
    glyphs['D'] = (rect(0,273,7,321) | rect(7,273,25,280) |
                   rect(25,279,31,286) | rect(30,285,36,309) |
                   rect(25,308,31,315) | rect(7,314,25,321))
    glyphs['k'] = extract(299,306)
    for step in range(4):
        glyphs['k'] |= rect(19-step*4,291+step*3,29-step*4,297+step*3)
        glyphs['k'] |= rect(7+step*4,305+step*3,17+step*4,312+step*3)
    glyphs['s'] = (rect(6,291,30,297) | rect(0,297,7,304) | rect(5,302,24,309) |
                   rect(23,307,30,316) | rect(0,315,24,321))
    line = set()
    cursor = 0
    for c in 'Dünya Makinesi':
        if c==' ':
            cursor+=18
            continue
        glyph=glyphs[c]
        line.update((cursor+x,y) for x,y in glyph)
        advance = 39 if c == 'a' else max(x for x,_ in glyph)+7
        cursor += advance
    return {(x+(640-cursor+6)//2,y) for x,y in line}


def translate_logo(w, h, original):
    assert (w, h) == (640, 360)
    rows = [row.copy() for row in original]
    left, top, right, bottom = 60, 262, 602, 332
    mask = set()
    for y in range(top, bottom):
        for x in range(left, right):
            r, g, b = original[y][x*4:x*4+3]
            if r >= 105 and g >= 105 and abs(r-g) <= 45:
                mask.update((px, py) for px in range(x-3, x+7)
                            for py in range(y-4, y+7)
                            if left <= px < right and top <= py < bottom)
    assert len(mask) > 1000, 'Original title ink was not found'
    for x, y in mask:
        samples = []
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            px, py, distance = x+dx, y+dy, 1
            while (px, py) in mask:
                px, py, distance = px+dx, py+dy, distance+1
            samples.append((1/distance, original[py][px*4:px*4+3]))
        weights = sum(weight for weight, _ in samples)
        rows[y][x*4:x*4+3] = bytes(round(sum(weight*color[c] for weight,color in samples)/weights)
                                   for c in range(3))
    for y in range(259, 341):
        weight = max(0, min(1, (y-259)/16, (341-y)/17)) * 0.38
        for x in range(20,w-20):
            fade=weight*min(1,(x-20)/35,(w-20-x)/35)
            for c, dark in enumerate((10, 11, 39)):
                i=x*4+c
                rows[y][i]=round(rows[y][i]*(1-fade)+dark*fade)
    letters = title_strokes(original)
    for dx,dy,color,alpha in ((3,4,(4,8,46),215), (2,2,(70,76,172),255),
                              (-1,1,(101,108,196),165), (0,-3,(151,154,196),175),
                              (0,-1,(202,207,241),255), (0,0,(255,255,255),255)):
        for x,y in letters:
            pos=(x+dx)*4
            row=rows[y+dy]
            for c,value in enumerate(color):
                row[pos+c]=(row[pos+c]*(255-alpha)+value*alpha+127)//255
    return rows


def main():
    stage = HERE/'stage'
    for relative in BOOT_ART:
        source = HERE/'source_snapshot'/relative
        source.parent.mkdir(parents=True, exist_ok=True)
        if not source.exists():
            shutil.copyfile(GAME/relative, source)
        w, h, original = texture(source)
        output = stage/relative
        if source.name == 'felix.xnb':
            # Oyun Felix anmasını ortak dosya yolundan yüklüyor.
            localized = output.parent/'tr/felix.xnb'
            assert texture(localized)[:2] == (w, h)
            shutil.copyfile(localized, output)
        else:
            write_texture(output,w,h,translate_logo(w,h,original))
        ow, oh, rows = texture(output)
        assert (w,h)==(ow,oh) and rows!=original
        png(HERE/('boot_tr_'+source.stem+'.png'),w,h,rows)


if __name__ == '__main__':
    main()
