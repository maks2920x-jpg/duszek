// Clawd.exe – launcher: wymaga własnego folderu, pobiera clawd.pyw (Python) i odpala go bez okna konsoli.
// Argumenty (do testów): --yes pomija pytanie o pobranie, --download-only nie uruchamia Pythona.
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Windows.Forms;

static class ClawdLauncher
{
    // Adres surowego pliku clawd.pyw (https). Można go podać też w pliku clawd.url obok exe albo w zmiennej CLAWD_URL.
    const string ScriptUrl = "https://raw.githubusercontent.com/maks2920x-jpg/duszek/main/clawd.pyw";

    static void Error(string text) { MessageBox.Show(text, "Clawd", MessageBoxButtons.OK, MessageBoxIcon.Error); }

    // Folder "własny": nie jest folderem użytkownika (Pulpit, Dokumenty, Pobrane...) ani rootem dysku
    // i nie ma w środku nic poza exe (i ewentualnie clawd.url / ustawienia).
    static bool OwnFolder(string dir, string exe)
    {
        string d = dir.TrimEnd('\\');
        string[] shared = {
            Environment.GetFolderPath(Environment.SpecialFolder.Desktop),
            Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),
            Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "Downloads"),
            Path.GetTempPath(),
        };
        if (Path.GetPathRoot(dir).TrimEnd('\\').Equals(d, StringComparison.OrdinalIgnoreCase)) return false;
        if (shared.Any(s => s.TrimEnd('\\').Equals(d, StringComparison.OrdinalIgnoreCase))) return false;
        string[] allowed = { Path.GetFileName(exe).ToLower(), "clawd.url", "ustawienia" };
        return Directory.GetFileSystemEntries(dir).All(e => allowed.Contains(Path.GetFileName(e).ToLower()));
    }

    [STAThread]
    static void Main(string[] args)
    {
        bool yes = args.Contains("--yes"), downloadOnly = args.Contains("--download-only");
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string exe = Process.GetCurrentProcess().MainModule.FileName;
        string script = Path.Combine(dir, "clawd.pyw");

        if (!File.Exists(script))
        {
            if (!OwnFolder(dir, exe))
            {
                MessageBox.Show("Clawd potrzebuje własnego folderu.\n\n1. Utwórz nowy, pusty folder (np. „Clawd”).\n2. Przenieś do niego Clawd.exe.\n3. Uruchom go stamtąd – sam pobierze resztę.",
                                "Clawd", MessageBoxButtons.OK, MessageBoxIcon.Information);
                return;
            }
            string url = Environment.GetEnvironmentVariable("CLAWD_URL");
            string urlFile = Path.Combine(dir, "clawd.url");
            if (string.IsNullOrWhiteSpace(url) && File.Exists(urlFile)) url = File.ReadAllText(urlFile).Trim();
            if (string.IsNullOrWhiteSpace(url)) url = ScriptUrl;
            if (string.IsNullOrWhiteSpace(url)) { Error("Brak adresu do pobrania clawd.pyw.\nWpisz go do pliku clawd.url obok Clawd.exe."); return; }
            // Link do strony pliku na GitHubie (…/blob/…) zamieniamy na link do samej zawartości (raw).
            if (url.StartsWith("https://github.com/") && url.Contains("/blob/"))
                url = url.Replace("https://github.com/", "https://raw.githubusercontent.com/").Replace("/blob/", "/");
            Uri uri;
            if (!Uri.TryCreate(url, UriKind.Absolute, out uri) || !(uri.Scheme == "https" || (uri.Scheme == "http" && uri.IsLoopback)))
            { Error("Adres musi zaczynać się od https://\n" + url); return; }

            if (!yes && MessageBox.Show("Pobrać clawd.pyw z:\n" + url + "\n\ndo folderu:\n" + dir + " ?", "Clawd",
                                        MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
            string tmp = script + ".tmp";
            try
            {
                ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072;  // TLS 1.2 (domyślnie wyłączony w .NET 4.0)
                using (WebClient wc = new WebClient()) wc.DownloadFile(uri, tmp);
                string head = File.ReadAllText(tmp).TrimStart();
                if (head.Length < 1000 || head.StartsWith("<")) throw new InvalidDataException("pobrano coś, co nie jest skryptem Pythona (strona HTML albo pusty plik)");
                File.Move(tmp, script);
            }
            catch (Exception e)
            {
                try { File.Delete(tmp); } catch { }
                Error("Nie udało się pobrać clawd.pyw:\n" + e.Message);
                return;
            }
        }
        if (downloadOnly) return;

        // Python 3.10 ma biblioteki Clawda; gdy brak go w standardowym miejscu, pyw.exe wybierze wersję.
        string py310 = Environment.ExpandEnvironmentVariables(@"%LOCALAPPDATA%\Programs\Python\Python310\pythonw.exe");
        ProcessStartInfo psi = File.Exists(py310)
            ? new ProcessStartInfo(py310, "\"" + script + "\"")
            : new ProcessStartInfo("pyw", "-3.10 \"" + script + "\"");
        psi.WorkingDirectory = dir;
        psi.UseShellExecute = false;
        psi.CreateNoWindow = true;

        try { Process.Start(psi); }
        catch (Exception e) { Error("Nie udało się uruchomić Pythona 3.10 (zainstaluj go z tkinterem):\n" + e.Message); }
    }
}
