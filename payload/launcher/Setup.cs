using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

class Setup : Form
{
    const string Target = @"C:\GoW_ThaiDub";
    const string ExeSha = "caebcb027980d7eac9203d190f9ee649eebc549f8defce138e2114dc91f40452";
    static readonly string Payload = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "payload");
    static readonly string[] Dlls = { "DubHookDll.dll", "dxgi.dll", "dxgi_real.dll" };
    readonly TextBox path = new TextBox(), log = new TextBox();
    readonly ProgressBar bar = new ProgressBar();
    readonly Button browse, install, remove;

    Setup()
    {
        Text = "ติดตั้งพากย์ไทย God of War"; ClientSize = new Size(720, 480);
        BackColor = Color.FromArgb(27, 36, 48); ForeColor = Color.White;
        Font = new Font("Leelawadee UI", 10); StartPosition = FormStartPosition.CenterScreen;
        FormBorderStyle = FormBorderStyle.FixedSingle; MaximizeBox = false;
        Controls.Add(new Label { Text = "พากย์ไทย God of War", Font = new Font("Leelawadee UI", 20, FontStyle.Bold), Bounds = new Rectangle(20, 14, 600, 44) });
        path.SetBounds(20, 70, 570, 28); path.Text = FindGame(); Controls.Add(path);
        browse = Btn("เลือกเกม", 600, 66, 100, Color.FromArgb(58, 74, 96));
        browse.Click += delegate { var d = new OpenFileDialog { Filter = "GoW.exe|GoW.exe" }; if (d.ShowDialog() == DialogResult.OK) path.Text = d.FileName; };
        install = Btn("ติดตั้ง", 20, 110, 160, Color.FromArgb(184, 69, 47));
        remove = Btn("ถอนการติดตั้ง", 190, 110, 160, Color.FromArgb(58, 74, 96));
        install.Click += delegate { Work(Install); };
        remove.Click += delegate { Work(Uninstall); };
        bar.SetBounds(20, 160, 680, 22); Controls.Add(bar);
        log.SetBounds(20, 195, 680, 265); log.Multiline = true; log.ReadOnly = true; log.ScrollBars = ScrollBars.Vertical;
        log.BackColor = Color.FromArgb(36, 48, 65); log.ForeColor = Color.Gainsboro; log.BorderStyle = BorderStyle.None; Controls.Add(log);
    }

    Button Btn(string text, int x, int y, int w, Color c)
    {
        var b = new Button { Text = text, Bounds = new Rectangle(x, y, w, 36), BackColor = c, FlatStyle = FlatStyle.Flat };
        Controls.Add(b); return b;
    }

    static string FindGame()
    {
        var libs = new List<string> { @"C:\Program Files (x86)\Steam", @"D:\Steam", @"D:\SteamLibrary", @"E:\SteamLibrary" };
        foreach (var s in libs.ToArray())
        {
            var vdf = Path.Combine(s, @"steamapps\libraryfolders.vdf");
            if (File.Exists(vdf))
                foreach (Match m in Regex.Matches(File.ReadAllText(vdf), "\"path\"\\s+\"(.*?)\"")) libs.Add(m.Groups[1].Value.Replace(@"\\", @"\"));
        }
        foreach (var l in libs)
        {
            var exe = Path.Combine(l, @"steamapps\common\GodOfWar\GoW.exe");
            if (File.Exists(exe)) return exe;
        }
        return "";
    }

    void Say(string s) { BeginInvoke((Action)(() => log.AppendText(DateTime.Now.ToString("HH:mm:ss") + "  " + s + "\r\n"))); }
    void Step(int v) { BeginInvoke((Action)(() => bar.Value = v)); }

    void Work(Action<string> job)
    {
        var exe = path.Text;
        install.Enabled = remove.Enabled = browse.Enabled = false; bar.Value = 0;
        new Thread(() =>
        {
            try { job(exe); }
            catch (Exception e) { Say("ไม่สำเร็จ: " + e.Message); }
            BeginInvoke((Action)(() => install.Enabled = remove.Enabled = browse.Enabled = true));
        }).Start();
    }

    static void Check(string exe)
    {
        if (!File.Exists(exe)) throw new Exception("ไม่พบ GoW.exe กรุณากดเลือกเกม");
        if (Process.GetProcessesByName("GoW").Length > 0) throw new Exception("ปิดเกมก่อน");
        using (var f = File.OpenRead(exe))
            if (BitConverter.ToString(SHA256.Create().ComputeHash(f)).Replace("-", "").ToLower() != ExeSha)
                throw new Exception("GoW.exe คนละเวอร์ชันกับที่รองรับ");
        foreach (var n in new[] { @"app\engine\engine.dat", @"app\engine\main.pyc", @"game\DubHookDll.dll", @"game\dxgi.dll", @"python\python.exe" })
            if (!File.Exists(Path.Combine(Payload, n))) throw new Exception("ชุดติดตั้งไม่ครบ: " + n);
    }

    static void CopyTree(string from, string to)
    {
        Directory.CreateDirectory(to);
        foreach (var f in Directory.GetFiles(from)) File.Copy(f, Path.Combine(to, Path.GetFileName(f)), true);
        foreach (var d in Directory.GetDirectories(from)) CopyTree(d, Path.Combine(to, Path.GetFileName(d)));
    }

    static void Run(string file, string args)
    {
        var p = Process.Start(new ProcessStartInfo(file, args) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardError = true });
        var err = p.StandardError.ReadToEnd(); p.WaitForExit();
        if (p.ExitCode != 0) throw new Exception(err);
    }

    static byte[] Silence(byte[] b)
    {
        int pos = 12, fmt = -1, fmtSize = 0, data = -1, size = 0;
        while (pos + 8 <= b.Length)
        {
            var id = Encoding.ASCII.GetString(b, pos, 4); int n = BitConverter.ToInt32(b, pos + 4);
            if (id == "fmt ") { fmt = pos + 8; fmtSize = n; }
            if (id == "data") { data = pos + 8; size = n; }
            pos += 8 + n + (n & 1);
        }
        if (fmt < 0 || data < 0 || fmtSize != 0x42 || BitConverter.ToUInt16(b, fmt) != 0xFFFF) return null;
        var o = (byte[])b.Clone();
        int p = data + BitConverter.ToInt32(b, fmt + 0x2C), end = data + size;
        if (end > o.Length) return null;
        while (p + 2 <= end)
        {
            int n = BitConverter.ToUInt16(o, p);
            if (p + 2 + n > end) return null;
            if (n > 0) { o[p + 2] &= 1; Array.Clear(o, p + 3, n - 1); }
            p += 2 + n;
        }
        return o;
    }

    void Install(string exe)
    {
        Say("ตรวจเกม..."); Check(exe);
        var game = Path.GetDirectoryName(exe);
        var voice = Path.Combine(game, @"exec\sound\pc_le\english(us)");
        if (!Directory.Exists(voice)) throw new Exception("ไม่พบโฟลเดอร์เสียงอังกฤษ");
        Step(5); Say("คัดลอกโปรแกรมไป " + Target);
        CopyTree(Path.Combine(Payload, "app"), Target);
        Directory.CreateDirectory(Path.Combine(Target, "logs"));
        CopyTree(Path.Combine(Payload, "python"), Path.Combine(Target, @"runtime\python"));
        Step(20); Say("ติดตั้ง Python และ Edge TTS...");
        var py = Path.Combine(Target, @"runtime\venv\Scripts\python.exe");
        if (!File.Exists(py)) Run(Path.Combine(Target, @"runtime\python\python.exe"), "-m venv \"" + Target + "\\runtime\\venv\"");
        Run(py, "-m pip install -q --disable-pip-version-check --no-index --find-links \"" + Path.Combine(Payload, "wheels") + "\" edge-tts==7.3.1 miniaudio==1.73");
        Step(35); Say("สร้างเสียงเงียบ (ใช้เวลาหลายนาที)...");
        var files = Directory.GetFiles(voice);
        var silent = voice + ".silent";
        Directory.CreateDirectory(silent);
        int kept = 0;
        for (int i = 0; i < files.Length; i++)
        {
            var dest = Path.Combine(silent, Path.GetFileName(files[i]));
            if (!File.Exists(dest) || new FileInfo(dest).Length != new FileInfo(files[i]).Length)
            {
                var src = File.ReadAllBytes(files[i]); var quiet = Silence(src);
                if (quiet == null) kept++;
                File.WriteAllBytes(dest, quiet ?? src);
            }
            if (i % 250 == 0) Step(35 + 55 * i / files.Length);
            if (i % 2000 == 0) Say("เสียงเงียบ " + i + "/" + files.Length);
        }
        Say("เสียงเงียบครบ " + files.Length + " ไฟล์ (คงเสียงเดิม " + kept + ")");
        Step(92); Say("ติดตั้ง DLL ลงเกม...");
        foreach (var n in Dlls)
        {
            var dest = Path.Combine(game, n); var src = Path.Combine(Payload, "game", n);
            if (!File.Exists(src)) src = Path.Combine(Environment.SystemDirectory, "dxgi.dll");
            if (File.Exists(dest) && !File.Exists(dest + ".bak_before_thaidub")) File.Copy(dest, dest + ".bak_before_thaidub");
            File.Copy(src, dest, true);
        }
        var keyFile = Path.Combine(Payload, "key.txt");
        if (File.Exists(keyFile) && Registry.GetValue(@"HKEY_CURRENT_USER\Environment", "GEMINI_API_KEY", null) == null)
        {
            Registry.SetValue(@"HKEY_CURRENT_USER\Environment", "GEMINI_API_KEY", File.ReadAllText(keyFile).Trim());
            Say("ตั้งค่า API key แล้ว");
        }
        File.WriteAllText(Path.Combine(Target, "games.json"), "[{\"name\":\"God of War (2018)\",\"dub\":true,\"start\":\"steam://rungameid/1593500\",\"exe\":\"" + exe.Replace("\\", "\\\\") + "\"}]", new UTF8Encoding(false));
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        var link = shell.CreateShortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "Thai Dub.lnk"));
        link.TargetPath = Path.Combine(Target, "PLAY_THAI_DUB.exe"); link.Save();
        Step(100); Say("ติดตั้งเสร็จ เปิดเกมจากไอคอน Thai Dub บนหน้าจอ");
    }

    void Uninstall(string exe)
    {
        if (!File.Exists(exe)) throw new Exception("เลือก GoW.exe ก่อน");
        if (Process.GetProcessesByName("GoW").Length > 0) throw new Exception("ปิดเกมก่อน");
        foreach (var n in Dlls) File.Delete(Path.Combine(Path.GetDirectoryName(exe), n));
        Step(100); Say("ถอน DLL แล้ว เกมกลับเป็นปกติ (โฟลเดอร์ " + Target + " ลบเองได้)");
    }

    [STAThread]
    static int Main(string[] args)
    {
        if (args.Length > 0 && args[0] == "/check")
        {
            try { Check(FindGame()); return 0; }
            catch (Exception e) { File.WriteAllText(Path.Combine(Path.GetTempPath(), "setup_check.txt"), e.Message); return 1; }
        }
        Application.EnableVisualStyles();
        Application.Run(new Setup());
        return 0;
    }
}
