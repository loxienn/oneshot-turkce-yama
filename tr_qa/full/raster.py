from collections import Counter
from pathlib import Path
import csv, hashlib, struct, zlib
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from game_paths import CLASSIC_GAME, CLASSIC_PATCH
GAME=CLASSIC_GAME
PNG=b'\x89PNG\r\n\x1a\n'
LOCALES={'es','fr','it','ja','ko','pt_br','ru','zh_cn','zh_cht','tr'}
AREAS=('Graphics/Pictures','Graphics/Journal','Graphics/Fogs/_/scenario1',
       'Graphics/Fogs/_/scenario2','Graphics/Characters','Graphics/Icons','Graphics/Tilesets','Graphics/Titles','Wallpaper')

def u16(data,p):
    return struct.unpack_from('<H',data,p)[0]

def u32(data,p):
    return struct.unpack_from('<I',data,p)[0]

def signed(data,p):
    return struct.unpack_from('<i',data,p)[0]

def headers(path):
    with path.open('rb') as f:
        d=f.read(54)
    if d.startswith(PNG):
        w,h,depth,color,enc,filter_,interlace=struct.unpack_from('>IIBBBBB',d,16)
        return ('PNG',w,h,depth,color)
    if d[:2]!=b'BM':
        raise ValueError(f'Unknown image {path}')
    size=u32(d,14)
    if size==12:
        w,h,bits=u16(d,18),u16(d,20),u16(d,24)
    else:
        w,h,bits=signed(d,18),abs(signed(d,22)),u16(d,28)
    return ('BMP',w,h,bits,size)

def bmp_pixels(path):
    data=path.read_bytes()
    _,w,h,bits,info=headers(path)
    start=u32(data,10)
    if bits not in (24,32) or info!=12 and u32(data,30)!=0:
        raise ValueError(f'Unsupported BMP: {path}')
    delta=bits//8
    stride=(w*delta+3)&~3
    rows=[]
    for y in range(h):
        inverted=info==12 or signed(data,22)>0
        row=data[start+(h-1-y if inverted else y)*stride:][:w*delta]
        out=bytearray(w*4)
        out[0::4]=row[2::delta]
        out[1::4]=row[1::delta]
        out[2::4]=row[0::delta]
        out[3::4]=b'\xff'*w
        rows.append(out)
    return w,h,rows

def paeth(a,b,c):
    p=a+b-c
    pa,pb,pc=abs(p-a),abs(p-b),abs(p-c)
    return a if pa<=pb and pa<=pc else b if pb<=pc else c

def png_pixels(path):
    raw=path.read_bytes()
    fmt,w,h,depth,mode=headers(path)
    channels={0:1,2:3,3:1,4:2,6:4}.get(mode)
    if not channels or depth not in (1,2,4,8) or (depth!=8 and mode not in (0,3)):
        raise ValueError(f'PNG depth/model unsupported: {path}')
    pos=8
    compressed=[]
    colors=b''
    transparency=b''
    while pos<len(raw):
        length,kind=struct.unpack_from('>I4s',raw,pos)
        v=raw[pos+8:pos+8+length]
        checksum=struct.unpack_from('>I',raw,pos+8+length)[0]
        if checksum!=zlib.crc32(kind+v):
            raise ValueError(f'PNG CRC diff: {path}')
        if kind==b'PLTE':
            colors=v
        if kind==b'tRNS':
            transparency=v
        if kind==b'IDAT':
            compressed.append(v)
        if kind==b'IEND':
            break
        pos+=12+length
    dec=zlib.decompress(b''.join(compressed))
    stride=(w*channels*depth+7)//8
    bpp=max(1,(channels*depth+7)//8)
    if len(dec)!=(stride+1)*h:
        raise ValueError(f'Interlaced or invalid PNG: {path}')
    prev=bytearray(stride)
    rows=[]
    for y in range(h):
        i=y*(stride+1)
        step=dec[i]
        scan=bytearray(dec[i+1:i+1+stride])
        if step==1:
            for x in range(bpp,stride): scan[x]=(scan[x]+scan[x-bpp])&255
        elif step==2:
            scan=bytearray((a+b)&255 for a,b in zip(scan,prev))
        elif step in (3,4):
            for x in range(stride):
                a=scan[x-bpp] if x>=bpp else 0
                c=prev[x-bpp] if x>=bpp else 0
                scan[x]=(scan[x]+((a+prev[x])//2 if step==3 else paeth(a,prev[x],c)))&255
        elif step!=0:
            raise ValueError(f'Invalid PNG filter: {path}')
        prev=scan
        if mode==6:
            rows.append(scan)
            continue
        out=bytearray(w*4)
        if mode==2:
            out[0::4]=scan[0::3]
            out[1::4]=scan[1::3]
            out[2::4]=scan[2::3]
            out[3::4]=b'\xff'*w
        else:
            mask=(1<<depth)-1
            for x in range(w):
                if depth<8:
                    pp=x*depth
                    v=(scan[pp//8]>>(8-depth-pp%8))&mask
                else:
                    v=scan[x*channels]
                if mode==3:
                    out[x*4:x*4+4]=colors[v*3:v*3+3]+bytes([transparency[v] if v<len(transparency) else 255])
                else:
                    c=v*255//mask
                    out[x*4:x*4+4]=bytes((c,c,c,scan[x*2+1] if mode==4 else 255))
        rows.append(out)
    return w,h,rows

def pixels(path):
    return png_pixels(path) if path.suffix=='.png' else bmp_pixels(path)

def chunk(kind,payload):
    return struct.pack('>I',len(payload))+kind+payload+struct.pack('>I',zlib.crc32(kind+payload))

def png(path,w,h,rows,mode=6):
    payload=b''.join(b'\0'+r for r in rows)
    path.write_bytes(PNG+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,mode,0,0,0))+
                     chunk(b'IDAT',zlib.compress(payload,6))+chunk(b'IEND',b''))

def inventory():
    entries=[]
    for area in AREAS:
        p=GAME/area
        if not p.is_dir():
            continue
        locales={child.name:child for child in p.iterdir() if child.is_dir() and child.name.casefold() in LOCALES}
        names={f.name for loc in locales.values() for f in loc.iterdir() if f.suffix in ('.png','.bmp')}
        for n in sorted(names):
            replacement=CLASSIC_PATCH/area/'tr'/n
            stock=p/n
            candidates=[loc/n for key,loc in locales.items() if key!='tr' and (loc/n).exists()]
            entries.append((area,n,stock if stock.exists() else None,
                            replacement if replacement.exists() else None,candidates))
    return entries

def thumbnails(target,paths,col=3,cell_w=360,cell_h=272):
    gap=6
    width=col*cell_w+(col-1)*gap
    height=((len(paths)+col-1)//col)*cell_h+((len(paths)+col-1)//col-1)*gap
    rows=[bytearray([28,30,37]*width) for y in range(height)]
    for i,path in enumerate(paths):
        if not path:
            continue
        w,h,source=pixels(path)
        scale=min(cell_w/w,cell_h/h,2)
        dw,dh=max(1,int(w*scale)),max(1,int(h*scale))
        offset_x=i%col*(cell_w+gap)+(cell_w-dw)//2
        offset_y=i//col*(cell_h+gap)+(cell_h-dh)//2
        for y in range(dh):
            source_row=source[int(y/scale)]
            target_row=rows[offset_y+y]
            for x in range(dw):
                p=int(x/scale)*4
                a=source_row[p+3]
                if not a:
                    continue
                q=(offset_x+x)*3
                if a==255:
                    target_row[q:q+3]=source_row[p:p+3]
                else:
                    for c in range(3):
                        target_row[q+c]=(source_row[p+c]*a+target_row[q+c]*(255-a)+127)//255
    png(target,width,height,rows,2)

def main():
    preview=HERE/'art'
    preview.mkdir(exist_ok=True)
    entries=inventory()
    with open(HERE/'asset_inventory.tsv','w',encoding='utf-8',newline='') as f:
        writer=csv.writer(f,delimiter='\t')
        writer.writerow(['hedef','kaynak','yüklü','emsal_dil','boyut','SHA256 kaynak'])
        for area,name,stock,installed,candidates in entries:
            size=headers(stock)[1:3] if stock else None
            writer.writerow([f'{area}/tr/{name}',stock.relative_to(GAME) if stock else '',
                             'var' if installed else 'yok',','.join(p.parent.name for p in candidates),
                             size,hashlib.sha256(stock.read_bytes()).hexdigest() if stock else ''])
    groups={}
    for a,n,stock,installed,other in entries:
        if not installed:
            groups.setdefault(a,[]).append((n,stock or (other[0] if other else None)))
    for area,items in groups.items():
        for i in range(0,len(items),9):
            selected=items[i:i+9]
            name=f'{area.split("/")[-1]}-{i//9+1}.png'
            thumbnails(preview/name,[p for _,p in selected])
            print(name,', '.join(n for n,_ in selected))
    print('Candidate total:',len(entries),'installed:',sum(bool(e[3]) for e in entries))

if __name__=='__main__':
    main()
