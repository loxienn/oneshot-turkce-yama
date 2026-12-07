"""Build the WME Windows installer using Inno Setup 6 (clean native setup stub)."""
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

from wme_tools import HERE, GAME
from stage_boot_art import BOOT_ART

WORKSPACE = HERE.parents[1]
sys.path.insert(0, str(WORKSPACE / 'tr_qa/inno'))
from inno_builder import (
    build_wme_iss,
    find_iscc,
    pe_report,
    run_inno_silent_install,
    run_inno_silent_uninstall,
    sha256_file,
)

STAGE = HERE / 'stage'
DELIVERY = WORKSPACE / 'Turkce-Yama-Kurucu'
ICON = WORKSPACE / 'tr_qa/inno/oneshot_wme.ico'
SHARED = ('gamedata/loc/language_metadata.json', 'content/terminus.xnb', 'content/terminus_doc.xnb', *BOOT_ART)
APP_VERSION = '1.0.2'


def digest(path: Path) -> str:
    return sha256_file(path)


def source_for(relative: Path) -> Path:
    path = GAME / relative
    if relative.as_posix() in SHARED:
        snapshot = HERE / 'source_snapshot' / relative
        if not snapshot.exists():
            snapshot.parent.mkdir(parents=True, exist_ok=True)
            source = path
            inno_orig = GAME / '.oneshot-tr-backup' / 'inno-orig' / relative
            if inno_orig.exists():
                source = inno_orig
            else:
                bak_root = GAME / '.oneshot-tr-backup'
                if bak_root.exists():
                    for d in sorted(bak_root.iterdir()):
                        cand = d / 'original' / relative
                        if cand.exists():
                            source = cand
                            break
            shutil.copy2(source, snapshot)
        return snapshot
    return path


def snapshot_dir(root: Path) -> dict:
    return {
        p.relative_to(root).as_posix().lower(): digest(p)
        for p in sorted(root.rglob('*'))
        if p.is_file() and '.oneshot-tr-backup' not in p.relative_to(root).parts
    }


def main():
    from locale_resources import check
    issues = check(STAGE)
    if issues:
        raise ValueError('Locale resources incomplete: ' + repr(issues))
    for relative in BOOT_ART:
        if (STAGE / relative).read_bytes() == source_for(Path(relative)).read_bytes():
            raise ValueError('Untranslated shared startup texture: ' + relative)

    iscc = find_iscc()
    checks_paths = {Path('OneShotMG.exe')}
    checks_paths.update(p.relative_to(GAME) for p in (GAME / 'gamedata/loc/es').rglob('*') if p.is_file())
    checks_paths.update(p.relative_to(GAME) for p in (GAME / 'gamedata/loc/en').rglob('*') if p.is_file())
    checks_paths.update(p.relative_to(GAME) for p in (GAME / 'gamedata/txt').glob('*.txt'))
    checks_paths.update(p.relative_to(GAME) for p in (GAME / 'gamedata/maps').glob('events_map*.json'))
    checks_paths.update(p.relative_to(GAME) for p in (GAME / 'gamedata').glob('oneshot_*.json'))
    checks_paths.update(p.relative_to(GAME) for p in (GAME / 'gamedata/twm').glob('*.json'))
    checks_paths.add(Path('gamedata/music/tracklist.json'))
    checks_paths.add(Path('content/the_world_machine/languages/en.xnb'))
    checks_paths.update(Path(p) for p in SHARED)

    payload = sorted(p.relative_to(STAGE) for p in STAGE.rglob('*') if p.is_file())
    for relative in payload:
        if relative.parts[0] == 'content' and 'tr' in relative.parts:
            base = Path(*(x for x in relative.parts if x != 'tr'))
            if (GAME / base).exists():
                checks_paths.add(base)

    checks = [(digest(source_for(p)), p.as_posix()) for p in sorted(checks_paths)]
    shared_set = set(SHARED)
    shared_hashes = {rel: digest(STAGE / rel) for rel in SHARED}

    # Keep standalone payload.zip updated
    manifest = ''.join(f'{digest(STAGE / p)}\t{p.as_posix()}\n' for p in payload)
    guards = ''.join(f'{h}\t{rel}\n' for h, rel in checks)
    archive = HERE / 'payload.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as output:
        for relative in payload:
            output.write(STAGE / relative, relative.as_posix())
        output.writestr('manifest.tsv', manifest)
        output.writestr('checks.tsv', guards)

    DELIVERY.mkdir(exist_ok=True)
    iss_path = WORKSPACE / 'tr_qa/inno/oneshot_wme.iss'
    iss_content = build_wme_iss(
        stage_dir=STAGE,
        out_dir=DELIVERY,
        output_base_filename='OneShot-WME-Turkce-Yama-Kur',
        icon_path=ICON,
        payload=payload,
        shared_set=shared_set,
        checks=checks,
        shared_hashes=shared_hashes,
        app_version=APP_VERSION,
    )
    iss_path.write_text(iss_content, encoding='utf-8-sig')

    if '--test-only' not in sys.argv:
        subprocess.run([str(iscc), '/Q', str(iss_path)], check=True)
    executable = DELIVERY / 'OneShot-WME-Turkce-Yama-Kur.exe'
    assert executable.exists()

    if '--compile-only' in sys.argv:
        print(json.dumps({'compiled': str(executable), 'sha256': digest(executable), 'pe_analysis': pe_report(executable)}, ensure_ascii=False, indent=2))
        return

    # Full end-to-end automated verification on an isolated temporary fixture
    with tempfile.TemporaryDirectory(prefix='oneshot-wme-selftest-') as tmp:
        fixture = Path(tmp) / 'OneShot World Machine Edition'
        fixture.mkdir()
        for rel in checks_paths:
            target = fixture / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source_for(rel), target)

        before = snapshot_dir(fixture)

        # 1) Fresh install
        run_inno_silent_install(executable, fixture)
        for rel in payload:
            assert (fixture / rel).exists() and digest(fixture / rel) == digest(STAGE / rel), rel
        metadata = (fixture / 'gamedata/loc/language_metadata.json').read_text(encoding='utf-8')
        assert len(re.findall(r'"lang_code"\s*:\s*"tr"', metadata)) == 1

        # 2) Idempotent re-install over already-patched shared files
        run_inno_silent_install(executable, fixture)
        for rel in payload:
            assert digest(fixture / rel) == digest(STAGE / rel), rel

        # 3) Clean uninstall restores byte-identical original fixture (including all 5 shared files!)
        run_inno_silent_uninstall(fixture)
        after = snapshot_dir(fixture)
        assert before == after, f'Uninstall mismatch: diff keys={set(before)^set(after)}'

        # 4) Altered game file must be rejected cleanly
        es_po = fixture / 'gamedata/loc/es/common_event_strs.po'
        saved_es = es_po.read_bytes()
        es_po.write_bytes(b'altered version')
        bad = subprocess.run(
            [str(executable), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', f'/DIR={str(fixture)}'],
            capture_output=True, text=True
        )
        assert bad.returncode != 0, 'Version guard failed to reject altered es catalog'
        assert not (fixture / 'gamedata/loc/tr/common_event_strs.po').exists()
        es_po.write_bytes(saved_es)

    pe = pe_report(executable)
    result = {
        'edition': 'OneShot: World Machine Edition',
        'installer_engine': 'Inno Setup 6 (ISCC)',
        'Steam_appid': 2915460,
        'Steam_buildid': 18066744,
        'installer': str(executable),
        'sha256': digest(executable),
        'bytes': executable.stat().st_size,
        'payload_files': len(payload),
        'source_guards': len(checks),
        'pe_analysis': pe,
        'transactional_self_tests': 'PASS',
        'game_executed': False,
        'saves_modified': False,
    }
    (HERE / 'build_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (DELIVERY / 'WME-SHA256.txt').write_text(digest(executable) + '  ' + executable.name + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
