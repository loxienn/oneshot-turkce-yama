from datetime import datetime
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import zipfile
from wme_tools import HERE, GAME
from stage_boot_art import BOOT_ART

WORKSPACE=HERE.parents[1]
BASE=HERE.parent/'full/steam_release/Installer.cs'
STAGE=HERE/'stage'
DELIVERY=WORKSPACE/'Turkce-Yama-Kurucu'
SHARED=('gamedata/loc/language_metadata.json','content/terminus.xnb','content/terminus_doc.xnb',*BOOT_ART)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def source_for(relative):
    if relative.as_posix() in SHARED:
        snapshot = HERE / 'source_snapshot' / relative
        if snapshot.is_file():
            return snapshot
    return GAME / relative


def source_code():
    code=BASE.read_text(encoding='utf-8')
    def replace(old,new):
        nonlocal code
        assert old in code,old
        code=code.replace(old,new)
    start=code.index('    private static bool Allowed(')
    end=code.index('    public static string Resolve(',start)
    code=code[:start]+'''    private static bool Allowed(string relative) {
        return relative == "gamedata/loc/language_metadata.json"
            || relative == "content/terminus.xnb" || relative == "content/terminus_doc.xnb"
            || relative == "content/the_world_machine/languages/tr.xnb"
            || relative == "content/the_world_machine/felix.xnb"
            || relative == "content/the_world_machine/logo_full.xnb"
            || (relative.StartsWith("gamedata/loc/tr/", StringComparison.Ordinal)
                && (relative.EndsWith(".po") || relative.EndsWith(".txt")))
            || (relative.StartsWith("content/", StringComparison.Ordinal)
                && relative.Contains("/tr/") && relative.EndsWith(".xnb"));
    }

    private static bool Config(string relative) { return false; }

'''+code[end:]
    replace('''        if (!File.Exists(System.IO.Path.Combine(root, "Data", "xScripts.rxdata"))
            || !File.Exists(System.IO.Path.Combine(root, "oneshot.exe")))
            throw new InvalidDataException("Normal OneShot Steam oyun klasörünü seçin. World Machine Edition için ayrı WME kurucusunu kullanın.");''',
'''        if (!File.Exists(System.IO.Path.Combine(root, "OneShotMG.exe"))
            || !Directory.Exists(System.IO.Path.Combine(root, "gamedata", "loc")))
            throw new InvalidDataException("OneShot: World Machine Edition Steam klasörünü seçin.");''')
    replace('''            if (!File.Exists(path) || Hash(File.ReadAllBytes(path)) != fields[0])''',
'''            if (!File.Exists(path) || (Hash(File.ReadAllBytes(path)) != fields[0]
                && !(Files.ContainsKey(fields[1])
                    && (File.ReadAllBytes(path).SequenceEqual(Files[fields[1]])
                        || BackedUpOriginalMatches(root, fields[1], fields[0])))))''')
    replace('''    public static void Validate(string root) {''',
'''    private static bool BackedUpOriginalMatches(string root, string relative, string expectedHash) {
        string parent = System.IO.Path.Combine(root, ".oneshot-tr-backup");
        if (!Directory.Exists(parent)) return false;
        foreach (string dir in Directory.GetDirectories(parent)) {
            string statePath = System.IO.Path.Combine(dir, "state.txt");
            if (!File.Exists(statePath) || File.ReadAllText(statePath) != "installed") continue;
            string saved = Resolve(dir, "original/" + relative);
            if (File.Exists(saved) && Hash(File.ReadAllBytes(saved)) == expectedHash) return true;
        }
        return false;
    }

    public static void Validate(string root) {''')
    start=code.index('    private static byte[] MergeConfig(')
    end=code.index('    private static List<PatchFile> Plan(',start)
    code=code[:start]+code[end:]
    start=code.index('        string[] configs =',code.index('private static List<PatchFile> Plan('))
    end=code.index('        foreach (var item in result)',start)
    code=code[:start]+code[end:]
    replace('new[] { "oneshot", "steamshim" }','new[] { "OneShotMG" }')
    replace('Oyunu açıp Ayarlar bölümünden Türkçe dilini seçin.',
            'Oyunu açıp Customize > Change Language menüsünden Türkçe dilini seçin.')
    replace('"Languages/tr.po"','"gamedata/loc/tr/common_event_strs.po"')
    start=code.index('        string[] configs =',code.index('public static void SelfTest('))
    end=code.index('        if (Install(root)',start)
    code=code[:start]+'''        string metadata = Utf8.GetString(File.ReadAllBytes(Resolve(root, "gamedata/loc/language_metadata.json")));
        if (Regex.Matches(metadata, "\\\"lang_code\\\"\\\\s*:\\\\s*\\\"tr\\\"").Count != 1)
            throw new Exception("Turkish language was not registered exactly once");
'''+code[end:]
    replace('"Languages/es.po"','"gamedata/loc/es/common_event_strs.po"')
    replace('appmanifest_420530.acf','appmanifest_2915460.acf')
    replace('File.Exists(System.IO.Path.Combine(candidate, "Data", "xScripts.rxdata"))',
            'File.Exists(System.IO.Path.Combine(candidate, "OneShotMG.exe"))')
    replace('Text = "OneShot Türkçe Yama"','Text = "OneShot WME Türkçe Yama"')
    replace('"OneShot — Türkçe yama"','"World Machine Edition — Türkçe yama"')
    replace('"Normal OneShot\'ın Steam oyun klasörünü seç."','"World Machine Edition Steam oyun klasörünü seç."')
    replace('Steam > steamapps > common > OneShot klasörünü seçin.',
            'Steam > steamapps > common > OneShot World Machine Edition klasörünü seçin.')
    replace('                + "\\nWorld Machine Edition için ayrı WME kurucusunu kullan."','')
    replace('Kurulumdan sonra oyunun Ayarlar bölümünden Türkçe dilini seç.',
            'Oyunda Customize > Change Language menüsünden Türkçe dilini seç.')
    replace('Local\\OneShotTurkceYamaInstaller','Local\\OneShotWMETurkceYamaInstaller')
    needle='''                Application.EnableVisualStyles();'''
    replace(needle,'''                if (args.Length == 2 && args[0] == "--install-quiet") {
                    Patch.Install(System.IO.Path.GetFullPath(args[1]));
                    return 0;
                }
'''+needle)
    replace('''                if (args.Length == 2 && args[0] == "--self-test") {
                    File.WriteAllText''',
'''                if (args.Length == 2 && args[0] == "--install-quiet") {
                    Console.Error.WriteLine(error.ToString());
                } else if (args.Length == 2 && args[0] == "--self-test") {
                    File.WriteAllText''')
    return code

def main():
    from locale_resources import check
    issues=check(STAGE)
    if issues:
        raise ValueError('Locale resources incomplete: '+repr(issues))
    for relative in BOOT_ART:
        if (STAGE/relative).read_bytes() == source_for(Path(relative)).read_bytes():
            raise ValueError('Untranslated shared startup texture: '+relative)
    checks={Path('OneShotMG.exe')}
    checks.update(p.relative_to(GAME) for p in (GAME/'gamedata/loc/es').rglob('*') if p.is_file())
    checks.update(p.relative_to(GAME) for p in (GAME/'gamedata/loc/en').rglob('*') if p.is_file())
    checks.update(p.relative_to(GAME) for p in (GAME/'gamedata/txt').glob('*.txt'))
    checks.update(p.relative_to(GAME) for p in (GAME/'gamedata/maps').glob('events_map*.json'))
    checks.update(p.relative_to(GAME) for p in (GAME/'gamedata').glob('oneshot_*.json'))
    checks.update(p.relative_to(GAME) for p in (GAME/'gamedata/twm').glob('*.json'))
    checks.add(Path('gamedata/music/tracklist.json'))
    checks.add(Path('content/the_world_machine/languages/en.xnb'))
    checks.update(Path(p) for p in SHARED)
    payload=sorted(p.relative_to(STAGE) for p in STAGE.rglob('*') if p.is_file())
    for relative in payload:
        if relative.parts[0]=='content' and 'tr' in relative.parts:
            base=Path(*(x for x in relative.parts if x!='tr'))
            if (GAME/base).exists():
                checks.add(base)
    manifest=''.join(f'{digest(STAGE/p)}\t{p.as_posix()}\n' for p in payload)
    guards=''.join(f'{digest(source_for(p))}\t{p.as_posix()}\n' for p in sorted(checks))
    archive=HERE/'payload.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as output:
        for relative in payload:
            output.write(STAGE/relative,relative.as_posix())
        output.writestr('manifest.tsv',manifest)
        output.writestr('checks.tsv',guards)
    (HERE/'Installer.cs').write_text(source_code(),encoding='utf-8')
    DELIVERY.mkdir(exist_ok=True)
    executable=DELIVERY/'OneShot-WME-Turkce-Yama-Kur.exe'
    compiler='C:/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([compiler,'/nologo','/target:winexe','/platform:anycpu','/optimize+',
                    '/reference:System.Windows.Forms.dll','/reference:System.Drawing.dll',
                    '/reference:System.IO.Compression.dll','/reference:System.IO.Compression.FileSystem.dll',
                    '/out:'+str(executable),'/resource:'+str(archive)+',payload.zip',str(HERE/'Installer.cs')],check=True)
    fixture=HERE/('test-game-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    fixture.mkdir()
    for relative in checks:
        target=fixture/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source_for(relative),target)
    subprocess.run([str(executable),'--self-test',str(fixture)],check=True)
    assert (fixture/'test-result.txt').read_text()=='PASS'
    result={'edition':'OneShot: World Machine Edition','Steam_appid':2915460,'Steam_buildid':18066744,
            'installer':str(executable),'sha256':digest(executable),'payload_files':len(payload),
            'source_guards':len(checks),'transactional_self_tests':'PASS',
            'game_executed':False,'saves_modified':False}
    (HERE/'build_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (DELIVERY/'WME-SHA256.txt').write_text(digest(executable)+'  '+executable.name+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
