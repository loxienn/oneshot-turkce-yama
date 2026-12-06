from dataclasses import dataclass
import codecs
import io
import json
import struct
from wme_tools import HERE, GAME, xnb, number, encoded_number
from raster import png

def integer(stream):
    return struct.unpack('<i',stream.read(4))[0]

def char(stream):
    decoder = codecs.getincrementaldecoder('utf-8')()
    while True:
        byte = stream.read(1)
        if not byte:
            raise EOFError('Truncated font character')
        value = decoder.decode(byte)
        if value:
            return value

@dataclass
class Glyph:
    rect: tuple
    crop: tuple
    kern: tuple

def read_font(path):
    header,readers,stream = xnb(path)
    assert number(stream)==1 and number(stream)==2
    fmt,width,height,mips=struct.unpack('<4i',stream.read(16))
    assert fmt==0 and mips==1
    size=integer(stream)
    rgba=stream.read(size)
    assert size==width*height*4
    lists=[]
    for _ in range(2):
        assert number(stream)==3
        lists.append([struct.unpack('<4i',stream.read(16)) for _ in range(integer(stream))])
    assert number(stream)==5
    chars=[char(stream) for _ in range(integer(stream))]
    line=integer(stream)
    spacing=struct.unpack('<f',stream.read(4))[0]
    assert number(stream)==7
    kern=[struct.unpack('<3f',stream.read(12)) for _ in range(integer(stream))]
    has_default=stream.read(1)
    default=char(stream) if has_default==b'\x01' else None
    assert stream.read()==b'' and len(chars)==len(kern)==len(lists[0])==len(lists[1])
    rows=[bytearray(rgba[i:i+width*4]) for i in range(0,size,width*4)]
    glyphs={c:Glyph(r,k,kern_) for c,r,k,kern_ in zip(chars,*lists,kern)}
    return readers,rows,glyphs,line,spacing,default

def bitmap(rows,glyph):
    x,y,w,h=glyph.rect
    return [bytearray(row[x*4:(x+w)*4]) for row in rows[y:y+h]]

def extend(name):
    source=HERE/'source_snapshot/content'/f'{name}.xnb'
    if not source.exists():
        source=GAME/'content'/f'{name}.xnb'
    readers,rows,glyphs,line,spacing,default=read_font(source)
    originals=dict(glyphs)
    width=len(rows[0])//4
    y=len(rows)+1
    original_rows=len(rows)
    rows.extend(bytearray(width*4) for _ in range(32))
    next_x=1

    def put(c,base,ink,top=None):
        nonlocal next_x,y
        h=len(ink); w=len(ink[0])//4
        if next_x+w+1>width:
            next_x=1; y+=24
        while len(rows)<=y+h:
            rows.append(bytearray(width*4))
        for dy,row in enumerate(ink):
            rows[y+dy][next_x*4:(next_x+w)*4]=row
        g=glyphs[base]
        crop=(g.crop[0],g.crop[1] if top is None else top,g.crop[2],g.crop[3])
        glyphs[c]=Glyph((next_x,y,w,h),crop,g.kern)
        next_x+=w+2

    for target,base,accent,plain in (('ğ','g','й','и'),('Ğ','G','Й','И')):
        g,a,p=glyphs[base],glyphs[accent],glyphs[plain]
        accent_height=p.crop[1]-a.crop[1]
        assert accent_height>0
        base_ink=bitmap(rows,g)
        mark=bitmap(rows,a)[:accent_height]
        top=min(g.crop[1],a.crop[1])
        bottom=g.crop[1]+len(base_ink)
        w=g.rect[2]
        ink=[bytearray(w*4) for _ in range(bottom-top)]
        for dy,row in enumerate(base_ink):
            ink[g.crop[1]-top+dy][:]=row
        for dy,row in enumerate(mark):
            shift=(w-len(row)//4)//2
            assert shift>=0
            ink[a.crop[1]-top+dy][shift*4:shift*4+len(row)]=row
        put(target,base,ink,top)
    for target,base,accent,plain in (('ş','s','ç','c'),('Ş','S','Ç','C')):
        g,a,p=glyphs[base],glyphs[accent],glyphs[plain]
        assert a.rect[2]==g.rect[2]
        mark=bitmap(rows,a)[p.rect[3]:]
        assert mark
        put(target,base,bitmap(rows,g)+mark)
    i=bitmap(rows,glyphs['i'])
    occupied=[j for j,row in enumerate(i) if any(row[3::4])]
    gap=next(j for j in range(occupied[0]+1,len(i)) if not any(i[j][3::4]))
    body=next(j for j in range(gap+1,len(i)) if any(i[j][3::4]))
    put('ı','i',i[body:],glyphs['i'].crop[1]+body)
    cap=bitmap(rows,glyphs['I'])
    dot=i[:gap]
    top=glyphs['I'].crop[1]-body
    ink=[bytearray(glyphs['I'].rect[2]*4) for _ in range(body)]+cap
    for dy,row in enumerate(dot):
        assert len(row)==len(ink[dy])
        ink[dy][:]=row
    put('İ','I',ink,top)
    quote=bitmap(rows,glyphs['"'])
    put('“','"',quote)
    put('”','"',quote)

    chars=sorted(glyphs)
    raw=bytearray(encoded_number(len(readers)))
    for reader in readers:
        data=reader.encode('utf-8')
        raw+=encoded_number(len(data))+data+struct.pack('<i',0)
    raw+=b'\x00\x01\x02'
    rgba=b''.join(rows)
    raw+=struct.pack('<5i',0,width,len(rows),1,len(rgba))+rgba
    for field in ('rect','crop'):
        raw+=b'\x03'+struct.pack('<i',len(chars))
        raw+=b''.join(struct.pack('<4i',*getattr(glyphs[c],field)) for c in chars)
    raw+=b'\x05'+struct.pack('<i',len(chars))+''.join(chars).encode('utf-8')
    raw+=struct.pack('<if',line,spacing)+b'\x07'+struct.pack('<i',len(chars))
    raw+=b''.join(struct.pack('<3f',*glyphs[c].kern) for c in chars)
    raw+=b'\x01'+default.encode('utf-8') if default is not None else b'\x00'
    # WME boşluk ve satır ölçülerini bu yazı tipi adlarıyla hesaplıyor.
    path=HERE/'stage/content'/f'{name}.xnb'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(b'XNBd\x05\x00'+struct.pack('<I',len(raw)+10)+raw)
    _,verify,vg,vl,vs,vd=read_font(path)
    assert vl==line and vs==spacing and vd==default and vg==glyphs
    assert verify[:original_rows]==rows[:original_rows]
    assert all(vg[c]==originals[c] for c in originals)
    assert all(c in vg for c in 'çÇğĞıİöÖşŞüÜ')
    png(HERE/f'{name}_atlas.png',width,len(rows),rows)
    return {'font':name,'original_glyphs':len(originals),'new_glyphs':len(glyphs)-len(originals),
            'line_spacing':line,'atlas':[width,len(rows)],'original_glyphs_unchanged':True}

if __name__=='__main__':
    result=[extend(name) for name in ('terminus','terminus_doc')]
    (HERE/'font_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))
