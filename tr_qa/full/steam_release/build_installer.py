from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import zipfile
from datetime import datetime
import sys

ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parents[2]
sys.path.insert(0,str(WORKSPACE/'tr_qa'))
from game_paths import CLASSIC_GAME, CLASSIC_PATCH
GAME = CLASSIC_GAME
SOURCE = CLASSIC_PATCH
DELIVERY = WORKSPACE / 'Turkce-Yama-Kurucu'
COMPILER = Path('C:/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    delivery = DELIVERY
    delivery.mkdir(exist_ok=True)
    payload = [
        Path('Languages/tr.po'), Path('Languages/internal/tr.po'),
        Path('Languages/safetext/tr/safe1.txt'), Path('Languages/safetext/tr/safe2.txt'),
    ]
    for folder in ('Graphics', 'Wallpaper'):
        payload.extend(p.relative_to(SOURCE) for p in (SOURCE / folder).rglob('*')
                       if p.is_file() and 'tr' in p.relative_to(SOURCE).parts[:-1]
                       and p.suffix in ('.bmp', '.png'))
    payload = sorted(set(payload))
    checks = {Path('Languages/es.po')}
    checks.update(Path(*(part for part in rel.parts if part != 'tr'))
                  for rel in payload if rel.parts[0] in ('Graphics', 'Wallpaper'))
    manifest = ''.join(f'{digest(SOURCE / rel)}\t{rel.as_posix()}\n' for rel in payload)
    requirements = ''.join(f'{digest(GAME / rel)}\t{rel.as_posix()}\n' for rel in sorted(checks))
    archive = ROOT / 'payload.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as output:
        for rel in payload:
            output.write(SOURCE / rel, rel.as_posix())
        output.writestr('manifest.tsv', manifest)
        output.writestr('checks.tsv', requirements)
    executable = delivery / 'OneShot-Turkce-Yama-Kur.exe'
    command = [
        str(COMPILER), '/nologo', '/target:winexe', '/platform:anycpu', '/optimize+',
        '/reference:System.Windows.Forms.dll', '/reference:System.Drawing.dll',
        '/reference:System.IO.Compression.dll', '/reference:System.IO.Compression.FileSystem.dll',
        '/out:' + str(executable), '/resource:' + str(archive) + ',payload.zip',
        str(ROOT / 'Installer.cs'),
    ]
    subprocess.run(command, check=True)
    fixture = ROOT / ('test-game-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    fixture.mkdir()
    for rel in checks:
        target = fixture / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(GAME / rel, target)
    (fixture / 'Data').mkdir()
    (fixture / 'Data/xScripts.rxdata').write_bytes(b'test fixture; never executed')
    (fixture / 'oneshot.exe').write_bytes(b'test fixture; never executed')
    config = {
        'Languages/language_fonts.ini': b'en=Terminus (TTF)\r\nfr=Terminus (TTF)\r\n',
        'Languages/internal/language_fonts.ini': b'\xef\xbb\xbfen=WenQuanYi Micro Hei\n',
        'Languages/internal/language_sizes.ini': b'en=12\r\ntr=15',
    }
    for rel, contents in config.items():
        target = fixture / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(contents)
    subprocess.run([str(executable), '--self-test', str(fixture)], check=True)
    assert (fixture / 'test-result.txt').read_text() == 'PASS'
    proof = {
        'kurucu_sha256': digest(executable), 'kurucu_bayt': executable.stat().st_size,
        'yama_dosyası': len(payload), 'kaynak_kontrolü': len(checks),
        'kurulum_yeniden_kurulum_geri_alma_kesinti_sürüm_yolu_testleri': 'PASS',
        'normal_Steam_kurulum_testi': 'Steam build 15977536 kaynaklarıyla kurulum testleri geçti; oyun çalıştırılmadı.',
        'World_Machine_Edition': 'Ayrı WME kurucusu kullanılır.',
    }
    (ROOT / 'build_result.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (delivery / 'SHA256.txt').write_text(digest(executable) + '  ' + executable.name + '\n', encoding='utf-8')
    print(json.dumps(proof, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
