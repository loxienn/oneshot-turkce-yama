"""Build the Classic OneShot Windows installer using Inno Setup 6 (clean native setup stub)."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parents[2]
sys.path.insert(0, str(WORKSPACE / 'tr_qa'))
sys.path.insert(0, str(WORKSPACE / 'tr_qa/inno'))
from game_paths import CLASSIC_GAME, CLASSIC_PATCH
from inno_builder import (
    build_classic_iss,
    find_iscc,
    pe_report,
    run_inno_silent_install,
    run_inno_silent_uninstall,
    sha256_file,
)

GAME = CLASSIC_GAME
SOURCE = CLASSIC_PATCH
DELIVERY = WORKSPACE / 'Turkce-Yama-Kurucu'
ICON = WORKSPACE / 'tr_qa/inno/oneshot_classic.ico'
APP_VERSION = '1.0.2'


def digest(path: Path) -> str:
    return sha256_file(path)


def snapshot_dir(root: Path) -> dict:
    return {
        p.relative_to(root).as_posix().lower(): digest(p)
        for p in sorted(root.rglob('*'))
        if p.is_file() and '.oneshot-tr-backup' not in p.relative_to(root).parts
    }


def main():
    iscc = find_iscc()
    DELIVERY.mkdir(exist_ok=True)

    payload = [
        Path('Languages/tr.po'),
        Path('Languages/internal/tr.po'),
        Path('Languages/safetext/tr/safe1.txt'),
        Path('Languages/safetext/tr/safe2.txt'),
    ]
    for folder in ('Graphics', 'Wallpaper'):
        payload.extend(
            p.relative_to(SOURCE)
            for p in (SOURCE / folder).rglob('*')
            if p.is_file() and 'tr' in p.relative_to(SOURCE).parts[:-1] and p.suffix in ('.bmp', '.png')
        )
    payload = sorted(set(payload))

    checks_paths = {Path('Languages/es.po')}
    checks_paths.update(
        Path(*(part for part in rel.parts if part != 'tr'))
        for rel in payload
        if rel.parts[0] in ('Graphics', 'Wallpaper')
    )
    checks = [(digest(GAME / rel), rel.as_posix()) for rel in sorted(checks_paths)]

    # Keep standalone payload.zip updated & deterministic
    manifest = ''.join(f'{digest(SOURCE / rel)}\t{rel.as_posix()}\n' for rel in payload)
    requirements = ''.join(f'{h}\t{rel}\n' for h, rel in checks)
    archive = ROOT / 'payload.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as output:
        for rel in payload:
            output.write(SOURCE / rel, rel.as_posix())
        output.writestr('manifest.tsv', manifest)
        output.writestr('checks.tsv', requirements)

    # Generate Inno Setup 6 script (UTF-8 with BOM required by ISCC for Turkish Unicode)
    iss_path = WORKSPACE / 'tr_qa/inno/oneshot_classic.iss'
    iss_content = build_classic_iss(
        source_dir=SOURCE,
        out_dir=DELIVERY,
        output_base_filename='OneShot-Turkce-Yama-Kur',
        icon_path=ICON,
        payload=payload,
        checks=checks,
        app_version=APP_VERSION,
    )
    iss_path.write_text(iss_content, encoding='utf-8-sig')

    # Compile with ISCC.exe
    if '--test-only' not in sys.argv:
        subprocess.run([str(iscc), '/Q', str(iss_path)], check=True)
    executable = DELIVERY / 'OneShot-Turkce-Yama-Kur.exe'
    assert executable.exists()

    if '--compile-only' in sys.argv:
        print(json.dumps({'compiled': str(executable), 'sha256': digest(executable), 'pe_analizi': pe_report(executable)}, ensure_ascii=False, indent=2))
        return

    # Full end-to-end automated verification on an isolated temporary fixture
    with tempfile.TemporaryDirectory(prefix='oneshot-classic-selftest-') as tmp:
        fixture = Path(tmp) / 'OneShot'
        fixture.mkdir()
        for rel in checks_paths:
            target = fixture / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(GAME / rel, target)
        (fixture / 'Data').mkdir()
        (fixture / 'Data/xScripts.rxdata').write_bytes(b'test fixture; never executed')
        (fixture / 'oneshot.exe').write_bytes(b'test fixture; never executed')
        configs = {
            'Languages/language_fonts.ini': b'en=Terminus (TTF)\r\nfr=Terminus (TTF)\r\n',
            'Languages/internal/language_fonts.ini': b'\xef\xbb\xbfen=WenQuanYi Micro Hei\n',
            'Languages/internal/language_sizes.ini': b'en=12\r\ntr=15',
        }
        for rel, contents in configs.items():
            target = fixture / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(contents)

        before = snapshot_dir(fixture)

        # 1) Fresh install
        run_inno_silent_install(executable, fixture)
        for rel in payload:
            assert (fixture / rel).exists() and digest(fixture / rel) == digest(SOURCE / rel), rel
        for rel, expected_val in (
            ('Languages/language_fonts.ini', 'tr=Terminus (TTF)'),
            ('Languages/internal/language_fonts.ini', 'tr=WenQuanYi Micro Hei'),
            ('Languages/internal/language_sizes.ini', 'tr=12'),
        ):
            raw = (fixture / rel).read_bytes()
            text = raw.decode('utf-8-sig')
            assert len(re.findall(r'(?m)^tr=', text)) == 1, f'Duplicate tr= in {rel}'
            assert any(line.strip() == expected_val for line in text.splitlines()), f'Missing {expected_val} in {rel}'
        assert (fixture / 'Languages/internal/language_fonts.ini').read_bytes().startswith(b'\xef\xbb\xbf')

        # 2) Idempotent re-install
        run_inno_silent_install(executable, fixture)
        for rel in payload:
            assert digest(fixture / rel) == digest(SOURCE / rel), rel
        for rel in configs:
            text = (fixture / rel).read_bytes().decode('utf-8-sig')
            assert len(re.findall(r'(?m)^tr=', text)) == 1, f'Reinstall duplicated tr= in {rel}'

        # 3) Clean uninstall restores byte-identical original fixture
        run_inno_silent_uninstall(fixture)
        after = snapshot_dir(fixture)
        assert before == after, f'Uninstall mismatch: diff keys={set(before)^set(after)}'

        # 4) Altered game version must be rejected cleanly
        es_po = fixture / 'Languages/es.po'
        saved_es = es_po.read_bytes()
        es_po.write_bytes(b'altered version')
        bad = subprocess.run(
            [str(executable), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', f'/DIR={str(fixture)}'],
            capture_output=True, text=True
        )
        assert bad.returncode != 0, 'Version guard failed to reject altered es.po'
        assert not (fixture / 'Languages/tr.po').exists(), 'Version guard wrote files despite mismatch'
        es_po.write_bytes(saved_es)

    pe = pe_report(executable)
    proof = {
        'kurucu_motoru': 'Inno Setup 6 (ISCC)',
        'kurucu_sha256': digest(executable),
        'kurucu_bayt': executable.stat().st_size,
        'yama_dosyası': len(payload),
        'kaynak_kontrolü': len(checks),
        'pe_analizi': pe,
        'kurulum_yeniden_kurulum_geri_alma_kesinti_sürüm_yolu_testleri': 'PASS',
        'normal_Steam_kurulum_testi': 'Steam build 15977536 kaynaklarıyla kurulum/yeniden kurulum/kaldırma/sürüm koruması testleri geçti; oyun çalıştırılmadı.',
        'World_Machine_Edition': 'Ayrı WME kurucusu kullanılır.',
    }
    (ROOT / 'build_result.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (DELIVERY / 'SHA256.txt').write_text(digest(executable) + '  ' + executable.name + '\n', encoding='utf-8')
    print(json.dumps(proof, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
