using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

internal sealed class PatchFile {
    public string Path;
    public byte[] Data;
    public byte[] Original;
}

internal static class Patch {
    private static readonly UTF8Encoding Utf8 = new UTF8Encoding(false, true);
    private static readonly Dictionary<string, byte[]> Files = Load();

    public static string Hash(byte[] bytes) {
        using (var sha = SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-", "").ToLowerInvariant();
    }

    private static Dictionary<string, byte[]> Load() {
        var files = new Dictionary<string, byte[]>(StringComparer.OrdinalIgnoreCase);
        using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
        using (var zip = new ZipArchive(stream, ZipArchiveMode.Read)) {
            foreach (var item in zip.Entries) {
                using (var output = new MemoryStream())
                using (var input = item.Open()) {
                    input.CopyTo(output);
                    files.Add(item.FullName, output.ToArray());
                }
            }
        }
        foreach (var line in Lines(files["manifest.tsv"])) {
            var fields = line.Split('\t');
            if (fields.Length != 2 || !Allowed(fields[1]) || Hash(files[fields[1]]) != fields[0])
                throw new InvalidDataException("Kurucu dosya doğrulaması başarısız.");
        }
        if (files.Count != Lines(files["manifest.tsv"]).Length + 2)
            throw new InvalidDataException("Kurucu dosya listesi tutarsız.");
        return files;
    }

    private static string[] Lines(byte[] bytes) {
        return Utf8.GetString(bytes).Split(new[] { "\r\n", "\n" }, StringSplitOptions.RemoveEmptyEntries);
    }

    private static bool Allowed(string relative) {
        return relative == "Languages/tr.po" || relative == "Languages/internal/tr.po"
            || relative == "Languages/safetext/tr/safe1.txt" || relative == "Languages/safetext/tr/safe2.txt"
            || ((relative.StartsWith("Graphics/", StringComparison.Ordinal) || relative.StartsWith("Wallpaper/", StringComparison.Ordinal))
                && relative.Contains("/tr/") && (relative.EndsWith(".png") || relative.EndsWith(".bmp")));
    }

    private static bool Config(string relative) {
        return relative == "Languages/language_fonts.ini" || relative == "Languages/internal/language_fonts.ini"
            || relative == "Languages/internal/language_sizes.ini";
    }

    public static string Resolve(string root, string relative) {
        if (relative.Contains(":") || relative.Contains("\\") || relative.Split('/').Contains(".."))
            throw new InvalidDataException("Geçersiz dosya yolu.");
        string absolute = System.IO.Path.GetFullPath(System.IO.Path.Combine(root, relative.Replace('/', System.IO.Path.DirectorySeparatorChar)));
        string prefix = System.IO.Path.GetFullPath(root).TrimEnd('\\') + "\\";
        if (!absolute.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException("Dosya oyun klasörünün dışında.");
        for (string part = absolute; !String.IsNullOrEmpty(part); part = System.IO.Path.GetDirectoryName(part)) {
            if ((File.Exists(part) || Directory.Exists(part)) && (File.GetAttributes(part) & FileAttributes.ReparsePoint) != 0)
                throw new IOException("Bağlantı içeren klasöre kurulum yapılamıyor: " + part);
            if (String.Equals(part.TrimEnd('\\'), root.TrimEnd('\\'), StringComparison.OrdinalIgnoreCase)) break;
        }
        return absolute;
    }

    public static void Validate(string root) {
        if (!File.Exists(System.IO.Path.Combine(root, "Data", "xScripts.rxdata"))
            || !File.Exists(System.IO.Path.Combine(root, "oneshot.exe")))
            throw new InvalidDataException("Normal OneShot Steam oyun klasörünü seçin. World Machine Edition için ayrı WME kurucusunu kullanın.");
        foreach (var line in Lines(Files["checks.tsv"])) {
            var fields = line.Split('\t');
            string path = Resolve(root, fields[1]);
            if (!File.Exists(path) || Hash(File.ReadAllBytes(path)) != fields[0])
                throw new InvalidDataException("Bu oyun sürümü kurucudaki dosyalarla eşleşmiyor: " + fields[1]);
        }
    }

    private static byte[] MergeConfig(byte[] original, string value) {
        bool bom = original.Length >= 3 && original[0] == 239 && original[1] == 187 && original[2] == 191;
        string text = Utf8.GetString(original, bom ? 3 : 0, original.Length - (bom ? 3 : 0));
        string newline = text.Contains("\r\n") ? "\r\n" : "\n";
        var pattern = new Regex(@"(?m)^tr=[^\r\n]*");
        if (pattern.Matches(text).Count > 1) throw new InvalidDataException("Türkçe yazı tipi girdisi tekrarlanıyor.");
        text = pattern.IsMatch(text) ? pattern.Replace(text, "tr=" + value)
            : text + (text.Length > 0 && !text.EndsWith("\n") ? newline : "") + "tr=" + value + newline;
        byte[] body = Utf8.GetBytes(text);
        return bom ? new byte[] { 239, 187, 191 }.Concat(body).ToArray() : body;
    }

    private static List<PatchFile> Plan(string root) {
        Validate(root);
        var result = new List<PatchFile>();
        foreach (var line in Lines(Files["manifest.tsv"])) {
            string relative = line.Split('\t')[1];
            result.Add(new PatchFile { Path = relative, Data = Files[relative] });
        }
        string[] configs = { "Languages/language_fonts.ini", "Languages/internal/language_fonts.ini",
            "Languages/internal/language_sizes.ini" };
        string[] values = { "Terminus (TTF)", "WenQuanYi Micro Hei", "12" };
        for (int i = 0; i < configs.Length; i++) {
            string file = Resolve(root, configs[i]);
            if (!File.Exists(file)) throw new FileNotFoundException("Yazı tipi ayarı bulunamadı.", file);
            result.Add(new PatchFile { Path = configs[i], Data = MergeConfig(File.ReadAllBytes(file), values[i]) });
        }
        foreach (var item in result) {
            string path = Resolve(root, item.Path);
            item.Original = File.Exists(path) ? File.ReadAllBytes(path) : null;
        }
        return result.Where(item => item.Original == null || !item.Data.SequenceEqual(item.Original)).ToList();
    }

    public static void AtomicWrite(string path, byte[] data) {
        string directory = System.IO.Path.GetDirectoryName(path);
        Directory.CreateDirectory(directory);
        string temporary = System.IO.Path.Combine(directory, System.IO.Path.GetRandomFileName());
        bool created = false;
        try {
            using (var stream = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None)) {
                created = true;
                stream.Write(data, 0, data.Length);
            }
            if (File.Exists(path)) File.Replace(temporary, path, null);
            else File.Move(temporary, path);
        } finally {
            if (created && File.Exists(temporary)) File.Delete(temporary);
        }
    }

    private static void Apply(string path, byte[] data) {
        if (data == null) File.Delete(path);
        else AtomicWrite(path, data);
    }

    private static void EnsureClosed() {
        foreach (var name in new[] { "oneshot", "steamshim" })
            if (Process.GetProcessesByName(name).Length > 0)
                throw new IOException("Kurulumdan önce OneShot oyununu kapatın.");
    }

    public static string Install(string root, int failAfter = -1) {
        EnsureClosed();
        var plan = Plan(root);
        if (plan.Count == 0) return "Bu Türkçe yama zaten kurulu.";
        string id = DateTime.Now.ToString("yyyyMMdd-HHmmss-fff") + "-" + Guid.NewGuid().ToString("N").Substring(0, 8);
        string backup = Resolve(root, ".oneshot-tr-backup/" + id);
        Directory.CreateDirectory(backup);
        var lines = new List<string>();
        foreach (var item in plan) {
            if (item.Original != null) AtomicWrite(Resolve(backup, "original/" + item.Path), item.Original);
            lines.Add(item.Path + "\t" + (item.Original == null ? "-" : Hash(item.Original)) + "\t" + Hash(item.Data));
        }
        File.WriteAllLines(System.IO.Path.Combine(backup, "plan.tsv"), lines, Utf8);
        File.WriteAllText(System.IO.Path.Combine(backup, "state.txt"), "pending", Utf8);
        var written = new List<PatchFile>();
        try {
            foreach (var item in plan) {
                string path = Resolve(root, item.Path);
                byte[] current = File.Exists(path) ? File.ReadAllBytes(path) : null;
                if ((current == null) != (item.Original == null) || (current != null && !current.SequenceEqual(item.Original)))
                    throw new IOException("Kurulum sırasında bir dosya değişti: " + item.Path);
                AtomicWrite(path, item.Data);
                written.Add(item);
                if (!File.ReadAllBytes(path).SequenceEqual(item.Data))
                    throw new IOException("Kurulan dosya doğrulanamadı: " + item.Path);
                if (failAfter == written.Count) throw new IOException("Test kesintisi.");
            }
            File.WriteAllText(System.IO.Path.Combine(backup, "state.txt"), "installed", Utf8);
        } catch (Exception failure) {
            var rollbackErrors = new List<string>();
            foreach (var item in Enumerable.Reverse(written)) {
                try { Apply(Resolve(root, item.Path), item.Original); }
                catch (Exception error) { rollbackErrors.Add(item.Path + " " + error.Message); }
            }
            File.WriteAllText(System.IO.Path.Combine(backup, "state.txt"), rollbackErrors.Count == 0 ? "rolledback" : "recovery-needed", Utf8);
            if (rollbackErrors.Count > 0)
                throw new IOException(failure.Message + "\nGeri alma tamamlanamadı. Yedek: " + backup + "\n" + String.Join("\n", rollbackErrors));
            throw;
        }
        return "Türkçe yama kuruldu. Oyunu açıp Ayarlar bölümünden Türkçe dilini seçin.\n\nYedek: " + backup;
    }

    public static string Uninstall(string root) {
        EnsureClosed();
        string parent = Resolve(root, ".oneshot-tr-backup");
        if (!Directory.Exists(parent)) throw new IOException("Bu kurucuya ait yedek bulunamadı.");
        string backup = Directory.GetDirectories(parent).OrderByDescending(path => path, StringComparer.Ordinal)
            .FirstOrDefault(path => File.Exists(System.IO.Path.Combine(path, "state.txt"))
                && File.ReadAllText(System.IO.Path.Combine(path, "state.txt")) == "installed");
        if (backup == null) throw new IOException("Geri alınacak kurulum bulunamadı.");
        Resolve(root, ".oneshot-tr-backup/" + System.IO.Path.GetFileName(backup));
        var plan = new List<PatchFile>();
        foreach (var line in File.ReadAllLines(System.IO.Path.Combine(backup, "plan.tsv"), Utf8)) {
            var fields = line.Split('\t');
            if (fields.Length != 3 || (!Allowed(fields[0]) && !Config(fields[0])))
                throw new InvalidDataException("Yedek kaydı geçersiz.");
            string path = Resolve(root, fields[0]);
            if (!File.Exists(path) || Hash(File.ReadAllBytes(path)) != fields[2])
                throw new IOException("Kurulumdan sonra değişen dosya bulundu: " + fields[0]);
            byte[] original = fields[1] == "-" ? null : File.ReadAllBytes(Resolve(backup, "original/" + fields[0]));
            if (original != null && Hash(original) != fields[1]) throw new IOException("Yedek dosya bozulmuş.");
            plan.Add(new PatchFile { Path = fields[0], Original = original, Data = File.ReadAllBytes(path) });
        }
        var written = new List<PatchFile>();
        try {
            foreach (var item in plan) {
                Apply(Resolve(root, item.Path), item.Original);
                written.Add(item);
            }
            File.WriteAllText(System.IO.Path.Combine(backup, "state.txt"), "uninstalled", Utf8);
        } catch {
            foreach (var item in Enumerable.Reverse(written)) AtomicWrite(Resolve(root, item.Path), item.Data);
            throw;
        }
        return "Kurulum geri alındı.";
    }

    public static void SelfTest(string root) {
        var before = Snapshot(root);
        Install(root);
        if (!File.Exists(Resolve(root, "Languages/tr.po"))) throw new Exception("Install did not create catalog");
        string[] configs = { "Languages/language_fonts.ini", "Languages/internal/language_fonts.ini",
            "Languages/internal/language_sizes.ini" };
        foreach (string relative in configs) {
            string contents = Utf8.GetString(File.ReadAllBytes(Resolve(root, relative)));
            if (Regex.Matches(contents, @"(?m)^tr=").Count != 1)
                throw new Exception("Turkish config was not inserted exactly once");
        }
        if (Install(root) != "Bu Türkçe yama zaten kurulu.") throw new Exception("Retry was not idempotent");
        Uninstall(root);
        if (!Same(before, Snapshot(root))) throw new Exception("Uninstall did not restore original bytes");
        bool failed = false;
        try { Install(root, 3); } catch (IOException) { failed = true; }
        if (!failed || !Same(before, Snapshot(root))) throw new Exception("Rollback test failed");
        bool escaped = false;
        try { Resolve(root, "../outside.txt"); } catch (InvalidDataException) { escaped = true; }
        if (!escaped) throw new Exception("Path traversal test failed");
        string altered = Resolve(root, "Languages/es.po");
        byte[] saved = File.ReadAllBytes(altered);
        File.WriteAllText(altered, "different version", Utf8);
        bool incompatible = false;
        try { Install(root); } catch (InvalidDataException) { incompatible = true; }
        AtomicWrite(altered, saved);
        if (!incompatible || !Same(before, Snapshot(root))) throw new Exception("Version guard failed");
        string previousCatalog = Resolve(root, "Languages/tr.po");
        byte[] prior = Utf8.GetBytes("Önceki Türkçe yama");
        AtomicWrite(previousCatalog, prior);
        Install(root);
        Uninstall(root);
        if (!File.ReadAllBytes(previousCatalog).SequenceEqual(prior))
            throw new Exception("Previous Turkish patch was not restored");
        File.Delete(previousCatalog);
        if (!Same(before, Snapshot(root))) throw new Exception("Upgrade changed unrelated files");
    }

    private static Dictionary<string, string> Snapshot(string root) {
        return Directory.GetFiles(root, "*", SearchOption.AllDirectories)
            .Where(path => !path.Contains(System.IO.Path.DirectorySeparatorChar + ".oneshot-tr-backup" + System.IO.Path.DirectorySeparatorChar))
            .ToDictionary(path => path.Substring(root.Length), path => Hash(File.ReadAllBytes(path)), StringComparer.OrdinalIgnoreCase);
    }

    private static bool Same(Dictionary<string, string> a, Dictionary<string, string> b) {
        return a.Count == b.Count && a.All(pair => b.ContainsKey(pair.Key) && b[pair.Key] == pair.Value);
    }
}

internal static class SteamFolders {
    public static string ReadWarning = "";

    public static List<string> Find() {
        var libraries = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var key in new[] { @"HKEY_CURRENT_USER\Software\Valve\Steam",
                                    @"HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Valve\Steam" }) {
            try {
                var value = Registry.GetValue(key, key.Contains("CURRENT_USER") ? "SteamPath" : "InstallPath", null) as string;
                if (!String.IsNullOrEmpty(value)) libraries.Add(value);
            } catch (System.Security.SecurityException) {
                ReadWarning = "Steam kayıt defteri okunamadı. Oyun klasörünü elle seçebilirsin.";
            } catch (UnauthorizedAccessException) {
                ReadWarning = "Steam kayıt defterine erişilemiyor. Oyun klasörünü elle seçebilirsin.";
            }
        }
        libraries.Add(System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), "Steam"));
        foreach (string library in libraries.ToArray()) {
            string vdf = System.IO.Path.Combine(library, "steamapps", "libraryfolders.vdf");
            if (!File.Exists(vdf)) continue;
            foreach (Match item in Regex.Matches(File.ReadAllText(vdf), "\"path\"\\s*\"([^\"]+)\""))
                libraries.Add(item.Groups[1].Value.Replace(@"\\", @"\"));
        }
        var folders = new List<string>();
        foreach (var library in libraries) {
            string steamapps = System.IO.Path.Combine(library, "steamapps");
            string manifest = System.IO.Path.Combine(steamapps, "appmanifest_420530.acf");
            if (!File.Exists(manifest)) continue;
            var match = Regex.Match(File.ReadAllText(manifest), "\"installdir\"\\s*\"([^\"]+)\"");
            if (!match.Success) continue;
            string name = match.Groups[1].Value;
            if (name != System.IO.Path.GetFileName(name) || name == "..") continue;
            string candidate = System.IO.Path.Combine(steamapps, "common", name);
            if (File.Exists(System.IO.Path.Combine(candidate, "Data", "xScripts.rxdata"))) folders.Add(candidate);
        }
        return folders.Distinct(StringComparer.OrdinalIgnoreCase).ToList();
    }
}

internal sealed class InstallerForm : Form {
    private readonly TextBox folder = new TextBox();
    private readonly Label status = new Label();
    private readonly Button install = new Button();
    private readonly Button restore = new Button();
    private readonly Button browse = new Button();

    public InstallerForm() {
        Text = "OneShot Türkçe Yama";
        ClientSize = new Size(680, 300);
        Font = new Font("Segoe UI", 10);
        StartPosition = FormStartPosition.CenterScreen;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        var title = new Label { Text = "OneShot — Türkçe yama", AutoSize = true, Location = new Point(24, 20), Font = new Font(Font.FontFamily, 17) };
        var hint = new Label { Text = "Normal OneShot'ın Steam oyun klasörünü seç.", AutoSize = true, Location = new Point(24, 66) };
        folder.SetBounds(24, 95, 510, 28);
        browse.Text = "Klasör seç";
        browse.SetBounds(546, 94, 110, 30);
        browse.Click += delegate {
            using (var picker = new FolderBrowserDialog()) {
                picker.Description = "Steam > steamapps > common > OneShot klasörünü seçin.";
                if (Directory.Exists(folder.Text)) picker.SelectedPath = folder.Text;
                if (picker.ShowDialog(this) == DialogResult.OK) { folder.Text = picker.SelectedPath; UpdateStatus(); }
            }
        };
        status.SetBounds(24, 138, 632, 60);
        install.Text = "Türkçe yamayı kur";
        install.SetBounds(24, 220, 210, 42);
        restore.Text = "Kurulumu geri al";
        restore.SetBounds(250, 220, 190, 42);
        install.Click += delegate { Run(false); };
        restore.Click += delegate { Run(true); };
        Controls.AddRange(new Control[] { title, hint, folder, browse, status, install, restore });
        var found = SteamFolders.Find();
        if (found.Count > 0) folder.Text = found[0];
        UpdateStatus();
    }

    private void UpdateStatus() {
        status.Text = String.IsNullOrEmpty(folder.Text)
            ? (SteamFolders.ReadWarning.Length > 0 ? SteamFolders.ReadWarning : "Steam kurulumu bulunamadı. Oyun klasörünü elle seçebilirsin.")
                + "\nWorld Machine Edition için ayrı WME kurucusunu kullan."
            : "Kurucu sürümü ve dosyaları doğrulayacak, kurulum öncesi yedek alacak.\nKurulumdan sonra oyunun Ayarlar bölümünden Türkçe dilini seç.";
    }

    private void Run(bool undo) {
        if (String.IsNullOrWhiteSpace(folder.Text)) { MessageBox.Show(this, "Önce oyun klasörünü seçin."); return; }
        string target = System.IO.Path.GetFullPath(folder.Text);
        install.Enabled = restore.Enabled = browse.Enabled = folder.Enabled = false;
        UseWaitCursor = true;
        try {
            string result = undo ? Patch.Uninstall(target) : Patch.Install(target);
            status.Text = undo ? "Kurulum geri alındı." : "Türkçe yama hazır.";
            MessageBox.Show(this, result, Text, MessageBoxButtons.OK, MessageBoxIcon.Information);
        } catch (UnauthorizedAccessException) {
            if (MessageBox.Show(this, "Bu klasöre yazmak için yönetici izni gerekiyor. Kurucu yönetici olarak yeniden açılsın mı?",
                Text, MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes) {
                var process = new ProcessStartInfo(Application.ExecutablePath,
                    (undo ? "--uninstall " : "--install ") + "\"" + target + "\"") { UseShellExecute = true, Verb = "runas" };
                try { Process.Start(process); Close(); } catch (System.ComponentModel.Win32Exception error) { status.Text = error.Message; }
            }
        } catch (Exception error) {
            MessageBox.Show(this, error.Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Error);
        } finally {
            install.Enabled = restore.Enabled = browse.Enabled = folder.Enabled = true;
            UseWaitCursor = false;
        }
    }
}

internal static class Program {
    [STAThread]
    private static int Main(string[] args) {
        bool created;
        using (var mutex = new Mutex(true, @"Local\OneShotTurkceYamaInstaller", out created)) {
            bool owned = created;
            if (!owned && args.Length == 2 && (args[0] == "--install" || args[0] == "--uninstall")) {
                // Yönetici yetkili süreç, üst süreç kapanırken başlayabilir.
                try { owned = mutex.WaitOne(TimeSpan.FromSeconds(30)); }
                catch (AbandonedMutexException) { owned = true; }
            }
            if (!owned) { MessageBox.Show("Türkçe yama kurucusu zaten açık."); return 1; }
            try {
                if (args.Length == 2 && args[0] == "--self-test") {
                    Patch.SelfTest(System.IO.Path.GetFullPath(args[1]));
                    using (var form = new InstallerForm()) {
                        if (form.Controls.Count != 7) throw new Exception("Installer interface initialization failed");
                    }
                    File.WriteAllText(System.IO.Path.Combine(args[1], "test-result.txt"), "PASS");
                    return 0;
                }
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                if (args.Length == 2 && (args[0] == "--install" || args[0] == "--uninstall")) {
                    string result = args[0] == "--install" ? Patch.Install(System.IO.Path.GetFullPath(args[1]))
                        : Patch.Uninstall(System.IO.Path.GetFullPath(args[1]));
                    MessageBox.Show(result, "OneShot Türkçe Yama");
                } else Application.Run(new InstallerForm());
                return 0;
            } catch (Exception error) {
                if (args.Length == 2 && args[0] == "--self-test") {
                    File.WriteAllText(System.IO.Path.Combine(args[1], "test-result.txt"), error.ToString());
                } else MessageBox.Show(error.Message, "OneShot Türkçe Yama", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return 1;
            } finally { mutex.ReleaseMutex(); }
        }
    }
}
