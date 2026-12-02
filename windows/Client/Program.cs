using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using System.Text.RegularExpressions;
using System.Text.Json;

internal static class Program
{
    [STAThread]
    static void Main()
    {
        using var mutex = new Mutex(true, @"Local\KidOnTrack.Client", out bool first);
        if (!first) return;
        ApplicationConfiguration.Initialize();
        Application.Run(new ClientWindow());
    }
}

sealed class ClientWindow : Form
{
    readonly string profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KidOnTrack", "Client");
    readonly WebView2 view = new() { Dock = DockStyle.Fill };
    readonly ToolStripStatusLabel status = new("Connect to your family server");
    Uri? origin;
    bool erasing, failed, navigating, purging, connecting;
    static readonly HttpClient health = new(new HttpClientHandler { AllowAutoRedirect = false, UseProxy = false, UseCookies = false })
        { Timeout = TimeSpan.FromSeconds(5), MaxResponseContentBufferSize = 4096 };
    string EraseMarker => Path.Combine(profile, "erase.pending");
    string AddressFile => Path.Combine(profile, "origin.txt");

    public ClientWindow()
    {
        Text = "KidOnTrack"; Width = 1100; Height = 760;
        var menu = new MenuStrip();
        var connect = new ToolStripMenuItem("Connect");
        var refresh = new ToolStripMenuItem("Refresh");
        var forget = new ToolStripMenuItem("Forget this server");
        menu.Items.AddRange([connect, refresh, forget]);
        var bar = new StatusStrip(); bar.Items.Add(status);
        Controls.Add(view); Controls.Add(bar); Controls.Add(menu); MainMenuStrip = menu;
        connect.Click += async (_, _) => await Connect();
        refresh.Click += (_, _) => Retry(true);
        Activated += (_, _) => { if (failed) Retry(false); };
        forget.Click += async (_, _) => await Forget();
        Shown += async (_, _) =>
        {
            try
            {
                Directory.CreateDirectory(profile);
                var env = await CoreWebView2Environment.CreateAsync(userDataFolder: Path.Combine(profile, "WebView"));
                await view.EnsureCoreWebView2Async(env);
                var core = view.CoreWebView2;
                core.Settings.AreHostObjectsAllowed = false;
                core.Settings.AreDevToolsEnabled = false;
                core.Settings.IsWebMessageEnabled = false;
                core.NavigationStarting += (_, e) => { if (!Allowed(e.Uri)) e.Cancel = true; else navigating = true; };
                core.FrameNavigationStarting += (_, e) => { if (!Allowed(e.Uri)) e.Cancel = true; };
                core.NewWindowRequested += (_, e) => e.Handled = true;
                core.ServerCertificateErrorDetected += (_, e) => e.Action = CoreWebView2ServerCertificateErrorAction.Cancel;
                core.NavigationCompleted += (_, e) =>
                {
                    navigating = false;
                    if (erasing) return;
                    failed = !e.IsSuccess;
                    status.Text = e.IsSuccess ? "KidOnTrack" : "Server unreachable or certificate invalid. Retry when connected.";
                };
                if (File.Exists(EraseMarker)) { await EraseConfirmed(); return; }
                if (File.Exists(AddressFile) && Parse(File.ReadAllText(AddressFile)) is Uri saved)
                {
                    origin = new Uri(saved.GetLeftPart(UriPartial.Authority));
                    core.Navigate(origin.AbsoluteUri);
                }
                else await Connect();
            }
            catch { status.Text = "WebView2 runtime unavailable or initialization failed."; }
        };
    }

    static Uri? Parse(string text)
    {
        if (!Uri.TryCreate(text.Trim(), UriKind.Absolute, out var uri) || uri.Scheme != "https"
            || uri.UserInfo.Length != 0 || uri.AbsolutePath != "/" || uri.Query.Length != 0
            || (uri.Fragment.Length != 0 && !Regex.IsMatch(uri.Fragment, @"^#pair=[A-Za-z0-9_-]{43}$")))
            return null;
        return uri;
    }

    bool Allowed(string address)
    {
        if (address == "about:blank") return true;
        return !erasing && origin is not null && Uri.TryCreate(address, UriKind.Absolute, out var uri)
            && uri.Scheme == "https" && uri.UserInfo.Length == 0
            && string.Equals(uri.GetLeftPart(UriPartial.Authority), origin.GetLeftPart(UriPartial.Authority), StringComparison.OrdinalIgnoreCase);
    }

    void Retry(bool explicitRequest)
    {
        if (erasing || origin is null || view.CoreWebView2 is null || navigating) return;
        if (failed) view.CoreWebView2.Navigate(origin.AbsoluteUri);
        else if (explicitRequest) view.Reload();
    }

    static string LocalServerSuggestion()
    {
        try
        {
            var path = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "KidOnTrack", "Server", "config.json");
            if (!File.Exists(path) || new FileInfo(path).Length > 16384) return "";
            using var config = JsonDocument.Parse(File.ReadAllText(path));
            var candidate = Parse(config.RootElement.GetProperty("origin").GetString() ?? "");
            return candidate is not null && candidate.Fragment.Length == 0 ? candidate.GetLeftPart(UriPartial.Authority) : "";
        }
        catch { return ""; }
    }

    static async Task<bool> IsTrustedKidOnTrack(Uri candidate)
    {
        try
        {
            // No invitation, cookie, credential, redirect or TLS override.
            using var response = await health.GetAsync(new Uri(candidate, "/api/health"));
            if (response.StatusCode != System.Net.HttpStatusCode.OK) return false;
            using var result = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
            return result.RootElement.GetProperty("application").GetString() == "KidOnTrack"
                && result.RootElement.GetProperty("status").GetString() == "ok";
        }
        catch { return false; }
    }

    async Task Connect()
    {
        if (view.CoreWebView2 is null || erasing || connecting || File.Exists(EraseMarker)) return;
        if (origin is not null) { status.Text = "Forget the current server before associating another one."; return; }
        using var dialog = new Form { Text = "Associate KidOnTrack", Width = 530, Height = 155, StartPosition = FormStartPosition.CenterParent };
        var box = new TextBox { Dock = DockStyle.Top, PlaceholderText = "HTTPS address or invitation link", Text = LocalServerSuggestion() };
        var button = new Button { Text = "Connect", Dock = DockStyle.Bottom, DialogResult = DialogResult.OK };
        dialog.Controls.Add(box); dialog.Controls.Add(button); dialog.AcceptButton = button;
        if (dialog.ShowDialog(this) != DialogResult.OK) return;
        var uri = Parse(box.Text);
        if (uri is null) { status.Text = "Use a trusted HTTPS address or an invitation link."; return; }
        var candidate = new Uri(uri.GetLeftPart(UriPartial.Authority));
        connecting = true;
        try
        {
            status.Text = "Checking the trusted KidOnTrack server…";
            if (!await IsTrustedKidOnTrack(candidate))
            {
                status.Text = "Server not verified. Check its address and certificate trust.";
                return;
            }
            if (erasing || origin is not null || IsDisposed) return;
            var temp = AddressFile + ".tmp";
            await File.WriteAllTextAsync(temp, candidate.GetLeftPart(UriPartial.Authority));
            File.Move(temp, AddressFile, overwrite: true);
            origin = candidate;
            failed = false;
            // The one-time invitation fragment is not persisted in the settings.
            view.CoreWebView2.Navigate(uri.AbsoluteUri);
        }
        catch { status.Text = "Unable to save the association. Retry or clear local data."; }
        finally { connecting = false; }
    }

    async Task Forget()
    {
        if (view.CoreWebView2 is null || connecting) return;
        if (MessageBox.Show(this, "Clear local data, including any unsynchronized changes?", "KidOnTrack", MessageBoxButtons.YesNo, MessageBoxIcon.Warning) != DialogResult.Yes) return;
        await EraseConfirmed();
    }

    async Task EraseConfirmed()
    {
        if (view.CoreWebView2 is null || purging) return;
        purging = true;
        erasing = true;
        try
        {
            // Resume an interrupted purge on the next launch before opening
            // the stored origin. Never enable a new account on partial purge.
            using (var marker = new FileStream(EraseMarker, FileMode.Create, FileAccess.Write, FileShare.None))
            {
                marker.WriteByte(1);
                marker.Flush(flushToDisk: true);
            }
            // Wait until the old page is gone so it cannot repopulate its
            // storage concurrently with the purge.
            var core = view.CoreWebView2;
            var blank = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
            EventHandler<CoreWebView2NavigationCompletedEventArgs> completed = (_, e) => {
                if (e.IsSuccess && core.Source == "about:blank") blank.TrySetResult(true);
            };
            core.NavigationCompleted += completed;
            try
            {
                core.Navigate("about:blank");
                await blank.Task.WaitAsync(TimeSpan.FromSeconds(10));
            }
            finally { core.NavigationCompleted -= completed; }
            await core.Profile.ClearBrowsingDataAsync(CoreWebView2BrowsingDataKinds.AllProfile);
            if (File.Exists(AddressFile)) File.Delete(AddressFile);
            if (File.Exists(AddressFile + ".tmp")) File.Delete(AddressFile + ".tmp");
            File.Delete(EraseMarker);
            origin = null; failed = false; navigating = false; erasing = false;
            status.Text = "Local data cleared";
        }
        catch { status.Text = "Unable to clear local data. Do not associate a new account."; }
        finally { purging = false; }
    }
}
