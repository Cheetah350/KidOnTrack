using KidOnTrack.Verification;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using System.Text.RegularExpressions;
using System.Text.Json;
using System.Diagnostics;
using System.Net.NetworkInformation;
using System.Net.Sockets;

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
    VerifiedShellStore.LoadedShell? verifiedShell;
    NativeBackupExport? backup;
    bool erasing, failed, navigating, purging, connecting, restartRequired, rendererFailed, tlsFailed;
    ulong? activeNavigationId;
    bool initialized;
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
        Activated += (_, _) => { if (failed && !restartRequired && !rendererFailed && !tlsFailed) Retry(false); };
        forget.Click += async (_, _) => await Forget();
        FormClosed += (_, _) => backup?.Close();
        Shown += async (_, _) =>
        {
            bool legacy = false;
            try
            {
                Directory.CreateDirectory(profile);
                var pins = NativeShellWeb.ReadAuthorization();
                legacy = pins is null;
                var profileState = NativeShellBootstrap.InspectProfile(profile, pins is not null);
                if (pins is not null)
                {
                    status.Text = "KidOnTrack";
                    verifiedShell = await Task.Run(() => NativeShellWeb.Load(profile, pins));
                    if (IsDisposed) return;
                }
                var env = await CoreWebView2Environment.CreateAsync(userDataFolder: Path.Combine(profile, "WebView"));
                await view.EnsureCoreWebView2Async(env);
                var core = view.CoreWebView2;
                core.Settings.AreHostObjectsAllowed = false;
                core.Settings.AreDevToolsEnabled = false;
                core.Settings.IsWebMessageEnabled = false;
                if (verifiedShell is not null)
                {
                    if (profileState == NativeShellBootstrap.ProfileState.MigrationRequired)
                    {
                        // No family document has been navigated. Remove ONLY
                        // executable web caches/registrations, never cookies,
                        // IndexedDB, LocalStorage, AllSite or AllProfile.
                        await core.Profile.ClearBrowsingDataAsync(CoreWebView2BrowsingDataKinds.ServiceWorkers |
                            CoreWebView2BrowsingDataKinds.CacheStorage | CoreWebView2BrowsingDataKinds.DiskCache);
                        if (IsDisposed) return;
                        NativeShellBootstrap.CompleteProfileMigration(profile);
                    }
                    await NativeShellWeb.Attach(core, () => erasing ? null : origin, verifiedShell);
                    backup = new NativeBackupExport(this, core, profile, () => erasing ? null : origin);
                    core.Settings.IsWebMessageEnabled = true;
                }
                core.NavigationStarting += (_, e) =>
                {
                    if (!erasing && verifiedShell is not null && origin is not null && e.IsUserInitiated &&
                        NativeOAuthRoute.Allows(origin, e.Uri))
                    {
                        e.Cancel = true;
                        try { Process.Start(new ProcessStartInfo(e.Uri) { UseShellExecute = true }); }
                        catch (System.ComponentModel.Win32Exception) { }
                        return;
                    }
                    if (!Allowed(e.Uri)) { e.Cancel = true; return; }
                    backup?.NavigationStarting();
                    activeNavigationId = e.NavigationId;
                    navigating = true;
                };
                core.FrameNavigationStarting += (_, e) => { if (!Allowed(e.Uri)) e.Cancel = true; };
                core.NewWindowRequested += (_, e) => e.Handled = true;
                core.ServerCertificateErrorDetected += (_, e) => e.Action = CoreWebView2ServerCertificateErrorAction.Cancel;
                core.ProcessFailed += (_, e) =>
                {
                    if (erasing || IsDisposed) return;
                    backup?.NavigationStarting();
                    if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited)
                    {
                        restartRequired = true;
                        failed = true; navigating = false;
                        status.Text = RecoveryNotice(true);
                    }
                    else if (!restartRequired && (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited ||
                             e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessUnresponsive))
                    {
                        rendererFailed = true;
                        failed = true; navigating = false;
                        status.Text = RecoveryNotice(false);
                    }
                };
                core.NavigationCompleted += (_, e) =>
                {
                    if (activeNavigationId != e.NavigationId) return;
                    navigating = false;
                    if (erasing || restartRequired || rendererFailed ||
                        e.WebErrorStatus == CoreWebView2WebErrorStatus.OperationCanceled) return;
                    failed = !e.IsSuccess || e.HttpStatusCode >= 400;
                    tlsFailed = failed && IsTlsFailure(e.WebErrorStatus);
                    if (!failed) backup?.NavigationCompleted();
                    status.Text = !failed ? "KidOnTrack" : ConnectionNotice(tlsFailed);
                };
                initialized = true;
                if (File.Exists(EraseMarker)) { await EraseConfirmed(); return; }
                if (File.Exists(AddressFile) && Parse(File.ReadAllText(AddressFile)) is Uri saved)
                {
                    origin = new Uri(saved.GetLeftPart(UriPartial.Authority));
                    core.Navigate(origin.AbsoluteUri);
                }
                else await Connect();
            }
            catch (NativeShellProfileException) { restartRequired = true; status.Text = NativeShellWeb.Notice(true); }
            catch { restartRequired = true; status.Text = legacy ? "WebView2 runtime unavailable or initialization failed." : NativeShellWeb.Notice(false); }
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
        if (verifiedShell is not null)
            return !erasing && origin is not null && NativeShellRoute.Decide(origin, address, "GET", true).Action == NativeShellRoute.Kind.Signed;
        return !erasing && origin is not null && Uri.TryCreate(address, UriKind.Absolute, out var uri)
            && uri.Scheme == "https" && uri.UserInfo.Length == 0
            && string.Equals(uri.GetLeftPart(UriPartial.Authority), origin.GetLeftPart(UriPartial.Authority), StringComparison.OrdinalIgnoreCase);
    }

    static string RecoveryNotice(bool restart)
    {
        return System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName switch
        {
            "fr" => restart ? "Fermez puis rouvrez le client. Les données locales sont conservées." : "L’interface s’est arrêtée. Réessayez sans effacer les données locales.",
            "nl" => restart ? "Sluit de client en open hem opnieuw. Lokale gegevens blijven bewaard." : "De interface is gestopt. Probeer opnieuw zonder lokale gegevens te wissen.",
            "de" => restart ? "Schließen und öffnen Sie den Client erneut. Lokale Daten bleiben erhalten." : "Die Oberfläche wurde beendet. Versuchen Sie es erneut, ohne lokale Daten zu löschen.",
            _ => restart ? "Close and reopen the client. Local data is retained." : "The interface stopped. Retry without clearing local data."
        };
    }

    static bool IsTlsFailure(CoreWebView2WebErrorStatus error) => error is
        CoreWebView2WebErrorStatus.CertificateCommonNameIsIncorrect or
        CoreWebView2WebErrorStatus.CertificateExpired or
        CoreWebView2WebErrorStatus.ClientCertificateContainsErrors or
        CoreWebView2WebErrorStatus.CertificateRevoked or
        CoreWebView2WebErrorStatus.CertificateIsInvalid;

    static string ConnectionNotice(bool tls)
    {
        return System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName switch
        {
            "fr" => tls ? "Certificat HTTPS non vérifié. Demandez à un parent de vérifier le serveur." : "Connexion ou interface indisponible. Réessayez sans effacer les données locales.",
            "nl" => tls ? "HTTPS-certificaat niet geverifieerd. Vraag een ouder de server te controleren." : "Verbinding of interface niet beschikbaar. Probeer opnieuw zonder lokale gegevens te wissen.",
            "de" => tls ? "HTTPS-Zertifikat nicht verifiziert. Bitte einen Elternteil, den Server zu prüfen." : "Verbindung oder Oberfläche nicht verfügbar. Versuche es erneut, ohne lokale Daten zu löschen.",
            _ => tls ? "HTTPS certificate not verified. Ask a parent to check the server." : "Connection or interface unavailable. Retry without clearing local data."
        };
    }

    void Retry(bool explicitRequest)
    {
        if (restartRequired) { status.Text = RecoveryNotice(true); return; }
        if (!initialized || erasing || origin is null || view.CoreWebView2 is null || navigating || (tlsFailed && !explicitRequest)) return;
        try
        {
            if (failed) { rendererFailed = false; view.CoreWebView2.Navigate(origin.AbsoluteUri); }
            else if (explicitRequest) view.Reload();
        }
        catch
        {
            // A browser process may die between the event and the retry.
            restartRequired = true;
            failed = true; navigating = false;
            status.Text = RecoveryNotice(true);
        }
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

    static string DiscoveryPath => Path.Combine(AppContext.BaseDirectory, "KidOnTrack.Discovery", "KidOnTrack.Discovery.exe");

    static string[] PrivateInterfaces()
    {
        try
        {
            return NetworkInterface.GetAllNetworkInterfaces()
                .Where(n => n.OperationalStatus == OperationalStatus.Up && n.NetworkInterfaceType != NetworkInterfaceType.Loopback)
                .SelectMany(n => n.GetIPProperties().UnicastAddresses)
                .Select(a => a.Address)
                .Where(a => a.AddressFamily == AddressFamily.InterNetwork)
                .Where(a => { var b = a.GetAddressBytes(); return b[0] == 10 ||
                    b[0] == 172 && b[1] >= 16 && b[1] <= 31 || b[0] == 192 && b[1] == 168; })
                .Select(a => a.ToString()).Distinct().Take(8).ToArray();
        }
        catch { return []; }
    }

    static async Task<string[]> Browse(CancellationToken cancellation)
    {
        var interfaces = PrivateInterfaces();
        if (interfaces.Length == 0 || !File.Exists(DiscoveryPath)) return [];
        using var process = new Process { StartInfo = new ProcessStartInfo(DiscoveryPath) {
            UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true } };
        if (!process.Start()) return [];
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellation);
        timeout.CancelAfter(TimeSpan.FromSeconds(15));
        var output = process.StandardOutput.ReadToEndAsync(timeout.Token);
        var errors = process.StandardError.ReadToEndAsync(timeout.Token);
        try
        {
            await process.StandardInput.WriteLineAsync(JsonSerializer.Serialize(interfaces));
            process.StandardInput.Close();
            await process.WaitForExitAsync(timeout.Token);
            var json = await output;
            await errors;
            if (process.ExitCode != 0 || json.Length > 8192) return [];
            return (JsonSerializer.Deserialize<string[]>(json) ?? []).Take(16)
                .Where(s => s.Length <= 240 && Parse(s) is Uri uri && uri.Fragment.Length == 0)
                .Distinct().ToArray();
        }
        finally
        {
            if (!process.HasExited) { process.Kill(entireProcessTree: true); await process.WaitForExitAsync(); }
            try { await Task.WhenAll(output, errors); } catch { }
        }
    }

    async Task Connect()
    {
        if (restartRequired) { status.Text = RecoveryNotice(true); return; }
        if (!initialized || view.CoreWebView2 is null || erasing || connecting || File.Exists(EraseMarker)) return;
        if (origin is not null) { status.Text = "Forget the current server before associating another one."; return; }
        using var dialog = new Form { Text = "Associate KidOnTrack", Width = 570, Height = 360, StartPosition = FormStartPosition.CenterParent };
        var box = new TextBox { Dock = DockStyle.Top, PlaceholderText = "HTTPS address or invitation link", Text = LocalServerSuggestion() };
        var button = new Button { Text = "Connect", Dock = DockStyle.Bottom, DialogResult = DialogResult.OK };
        var find = new Button { Dock = DockStyle.Top, Text = "Find local server", Enabled = File.Exists(DiscoveryPath) };
        var hints = new ListBox { Dock = DockStyle.Fill };
        var note = new Label { Dock = DockStyle.Top, AutoSize = true, Text = "Discovery results are unverified addresses." };
        using var cancel = new CancellationTokenSource();
        dialog.FormClosed += (_, _) => cancel.Cancel();
        hints.SelectedIndexChanged += (_, _) => { if (hints.SelectedItem is string choice) box.Text = choice; };
        find.Click += async (_, _) =>
        {
            find.Enabled = false; button.Enabled = false; hints.Items.Clear();
            note.Text = "Searching for local servers…";
            try
            {
                var result = await Browse(cancel.Token);
                if (dialog.IsDisposed || cancel.IsCancellationRequested) return;
                hints.Items.AddRange(result);
                note.Text = result.Length == 0 ? "No server found. Use its address or invitation link."
                    : "Select an unverified address, then Connect.";
            }
            catch { if (!dialog.IsDisposed) note.Text = "Discovery unavailable. Enter the address manually."; }
            finally { if (!dialog.IsDisposed) { find.Enabled = true; button.Enabled = true; } }
        };
        dialog.Controls.Add(hints); dialog.Controls.Add(note); dialog.Controls.Add(find);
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
        if (restartRequired) { status.Text = RecoveryNotice(true); return; }
        if (!initialized || view.CoreWebView2 is null || connecting) return;
        if (MessageBox.Show(this, "Clear local data, including any unsynchronized changes?", "KidOnTrack", MessageBoxButtons.YesNo, MessageBoxIcon.Warning) != DialogResult.Yes) return;
        await EraseConfirmed();
    }

    async Task EraseConfirmed()
    {
        if (view.CoreWebView2 is null || purging) return;
        purging = true;
        erasing = true;
        backup?.NavigationStarting();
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
