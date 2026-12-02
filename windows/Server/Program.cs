using System.Diagnostics;
using System.Text.Json;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using Microsoft.Win32;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;

internal static class Program
{
    [STAThread]
    static void Main()
    {
        using var mutex = new Mutex(true, @"Local\KidOnTrack.Server", out bool first);
        if (!first) return;
        ApplicationConfiguration.Initialize();
        Application.Run(new TrayHost());
    }
}

sealed class TrayHost : ApplicationContext
{
    readonly NotifyIcon icon = new() { Icon = SystemIcons.Application, Visible = true, Text = "KidOnTrack Server" };
    readonly string profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KidOnTrack", "Server");
    readonly ToolStripMenuItem status = new("Stopped") { Enabled = false };
    readonly ToolStripMenuItem start = new("Start");
    readonly ToolStripMenuItem stop = new("Stop");
    readonly ToolStripMenuItem open = new("Open KidOnTrack");
    readonly ToolStripMenuItem setup = new("First setup");
    readonly ToolStripMenuItem connection = new("Connection details");
    readonly ToolStripMenuItem renew = new("Replace TLS certificate");
    readonly ToolStripMenuItem announce = new("Discoverable for 2 minutes");
    readonly ToolStripMenuItem autostart = new("Start with Windows");
    readonly ToolStripMenuItem exit = new("Exit");
    readonly System.Windows.Forms.Timer monitor = new() { Interval = 3000 };
    static readonly HttpClient health = new(new HttpClientHandler { AllowAutoRedirect = false, UseProxy = false }) { Timeout = TimeSpan.FromSeconds(2), MaxResponseContentBufferSize = 4096 };
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    const string RunName = "KidOnTrack.Server";
    bool checking, ready;
    Process? backend, announcer;
    bool working;
    string BackendPath => Path.Combine(AppContext.BaseDirectory, "KidOnTrack.Backend", "KidOnTrack.Backend.exe");
    string ConfigPath => Path.Combine(profile, "config.json");

    public TrayHost()
    {
        icon.ContextMenuStrip = new ContextMenuStrip();
        icon.ContextMenuStrip.Items.AddRange([status, new ToolStripSeparator(), open, setup, connection, renew, announce, start, stop, autostart, new ToolStripSeparator(), exit]);
        setup.Click += async (_, _) => await Setup();
        connection.Click += async (_, _) => await ConnectionDetails();
        renew.Click += async (_, _) => await RenewCertificate();
        announce.Click += async (_, _) => await ToggleAnnouncement();
        start.Click += async (_, _) => await Start();
        stop.Click += async (_, _) => await Stop();
        open.Click += (_, _) => OpenBrowser();
        autostart.Click += (_, _) => ToggleAutostart();
        monitor.Tick += async (_, _) => await Probe();
        monitor.Start();
        exit.Click += async (_, _) => { await Stop(); monitor.Stop(); monitor.Dispose(); icon.Visible = false; icon.Dispose(); ExitThread(); };
        icon.DoubleClick += (_, _) => OpenBrowser();
        Update();
        if (File.Exists(ConfigPath)) _ = Start();
        else _ = Setup();
    }

    void Update()
    {
        bool running = backend is { HasExited: false };
        status.Text = running ? (ready ? "Server ready — trusted HTTPS" : "Server process running — HTTPS not yet verified") : "Stopped";
        setup.Enabled = !working && !File.Exists(ConfigPath) && !running;
        connection.Enabled = !working && File.Exists(ConfigPath);
        renew.Enabled = !working && !running && File.Exists(ConfigPath);
        bool advertising = announcer is { HasExited: false };
        announce.Enabled = !working && running;
        announce.Text = advertising ? "Stop discovery announcement" : "Discoverable for 2 minutes";
        start.Enabled = !working && File.Exists(ConfigPath) && !running;
        stop.Enabled = !working && running;
        open.Enabled = !working && running && ready;
        autostart.Enabled = !working && File.Exists(ConfigPath) && Environment.ProcessPath is not null;
        autostart.Checked = IsAutostartEnabled();
        exit.Enabled = !working;
    }

    string? StartupCommand => Environment.ProcessPath is string path ? "\"" + path + "\"" : null;

    bool IsAutostartEnabled()
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(RunKey);
            return StartupCommand is string cmd && string.Equals(key?.GetValue(RunName) as string, cmd, StringComparison.OrdinalIgnoreCase);
        }
        catch { return false; }
    }

    void ToggleAutostart()
    {
        try
        {
            if (StartupCommand is not string command || !File.Exists(ConfigPath)) return;
            using var key = Registry.CurrentUser.CreateSubKey(RunKey);
            if (string.Equals(key.GetValue(RunName) as string, command, StringComparison.OrdinalIgnoreCase))
                key.DeleteValue(RunName, false);
            else
                key.SetValue(RunName, command, RegistryValueKind.String);
        }
        catch { MessageBox.Show("Could not change the current user's startup preference."); }
        Update();
    }

    static string[] PrivateLanAddresses()
    {
        try
        {
            return NetworkInterface.GetAllNetworkInterfaces()
                .Where(n => n.OperationalStatus == OperationalStatus.Up && n.NetworkInterfaceType != NetworkInterfaceType.Loopback)
                .SelectMany(n => n.GetIPProperties().UnicastAddresses)
                .Select(a => a.Address)
                .Where(a => a.AddressFamily == AddressFamily.InterNetwork)
                .Where(a => {
                    var bytes = a.GetAddressBytes();
                    return bytes[0] == 10 || bytes[0] == 192 && bytes[1] == 168 || bytes[0] == 172 && bytes[1] >= 16 && bytes[1] <= 31;
                })
                .Select(a => a.ToString()).Distinct().OrderBy(a => a).ToArray();
        }
        catch { return []; }
    }

    Uri ConfiguredOrigin()
    {
        using var config = JsonDocument.Parse(File.ReadAllText(ConfigPath));
        var value = config.RootElement.GetProperty("origin").GetString();
        if (!Uri.TryCreate(value, UriKind.Absolute, out var uri) || uri.Scheme != "https"
            || uri.UserInfo.Length != 0 || uri.AbsolutePath != "/" || uri.Query.Length != 0 || uri.Fragment.Length != 0)
            throw new InvalidOperationException();
        return uri;
    }

    async Task Probe()
    {
        if (checking || working) return;
        if (backend is not { HasExited: false })
        {
            await StopAnnouncement();
            Update();
            return;
        }
        Update();
        checking = true;
        var process = backend;
        bool success = false;
        try
        {
            var endpoint = new Uri(ConfiguredOrigin(), "/api/health");
            using var response = await health.GetAsync(endpoint);
            if (response.IsSuccessStatusCode)
            {
                using var result = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
                success = result.RootElement.GetProperty("application").GetString() == "KidOnTrack"
                    && result.RootElement.GetProperty("status").GetString() == "ok"
                    && !string.IsNullOrEmpty(result.RootElement.GetProperty("version").GetString());
            }
        }
        catch { /* No TLS bypass and no proxy; readiness stays false. */ }
        finally
        {
            if (ReferenceEquals(process, backend)) { ready = success; Update(); }
            checking = false;
        }
    }

    Process Launch(string argument, bool capture = false)
    {
        var info = new ProcessStartInfo(BackendPath) {
            UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true
        };
        info.ArgumentList.Add(argument);
        var process = new Process { StartInfo = info, EnableRaisingEvents = true };
        process.OutputDataReceived += (_, _) => { };
        process.ErrorDataReceived += (_, _) => { };
        if (!process.Start()) throw new InvalidOperationException();
        if (!capture)
        {
            process.BeginOutputReadLine();
            process.BeginErrorReadLine();
        }
        return process;
    }

    async Task<Dictionary<string,string>> BackendJson(string action, Dictionary<string,string>? input = null)
    {
        using var process = Launch(action, capture: true);
        var output = process.StandardOutput.ReadToEndAsync();
        var error = process.StandardError.ReadToEndAsync();
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(60));
        try
        {
            if (input is not null) await process.StandardInput.WriteLineAsync(JsonSerializer.Serialize(input));
            process.StandardInput.Close();
            await process.WaitForExitAsync(timeout.Token);
            var json = await output;
            await error;
            if (process.ExitCode != 0 || json.Length > 8192) throw new InvalidOperationException();
            return JsonSerializer.Deserialize<Dictionary<string,string>>(json) ?? throw new InvalidOperationException();
        }
        catch
        {
            if (!process.HasExited) { process.Kill(entireProcessTree: true); await process.WaitForExitAsync(); }
            throw;
        }
    }

    static void ExportTrust(Dictionary<string,string> info, IWin32Window? owner = null)
    {
        if (!info.TryGetValue("trust", out var path) || !info.TryGetValue("sha256", out var expected))
            return;
        // Only a DER public certificate is exported; never export a PEM key.
        if (Path.GetFileName(path) != "trust.cer" || new FileInfo(path).Length > 16384)
            throw new InvalidOperationException();
        var data = File.ReadAllBytes(path);
        using var cert = X509CertificateLoader.LoadCertificate(data);
        if (!data.SequenceEqual(cert.RawData) ||
            !string.Equals(Convert.ToHexString(SHA256.HashData(data)), expected, StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException();
        var message = "Public certificate SHA-256:\n" + expected + "\n\n"
            + "Valid server certificate until " + info["expires"] + ".\n"
            + "Verify this fingerprint on each device before trusting the issuer. "
            + "Adding a root certificate can extend system trust; remove it when no longer needed. "
            + "Never share the server private key. No certificate will be installed automatically.\n\nExport the public certificate?";
        if (MessageBox.Show(owner, message, "KidOnTrack — certificate trust", MessageBoxButtons.YesNo,
            MessageBoxIcon.Warning) != DialogResult.Yes) return;
        using var picker = new SaveFileDialog { Filter = "Public certificate (*.cer)|*.cer",
            FileName = "KidOnTrack-trust.cer", AddExtension = true, DefaultExt = "cer", OverwritePrompt = true };
        if (picker.ShowDialog(owner) != DialogResult.OK) return;
        if (!string.Equals(Path.GetExtension(picker.FileName), ".cer", StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException();
        using var stream = new FileStream(picker.FileName, FileMode.CreateNew, FileAccess.Write, FileShare.None);
        stream.Write(data);
        stream.Flush(flushToDisk: true);
    }

    async Task ConnectionDetails()
    {
        if (working) return;
        working = true; Update();
        try
        {
            var info = await BackendJson("identity-info");
            var url = info["origin"];
            using var dialog = new Form { Text = "KidOnTrack — connection details", Width = 580, Height = 210,
                StartPosition = FormStartPosition.CenterScreen };
            var box = new TextBox { Dock = DockStyle.Top, ReadOnly = true, Text = url };
            var copy = new Button { Dock = DockStyle.Top, Text = "Copy HTTPS address", AutoSize = true };
            copy.Click += (_, _) => { try { Clipboard.SetText(url); } catch { } };
            var trust = new Button { Dock = DockStyle.Top, Text = "Verify / export public certificate",
                Enabled = info.ContainsKey("trust"), AutoSize = true };
            trust.Click += (_, _) => { try { ExportTrust(info, dialog); } catch { MessageBox.Show(dialog,"Certificate export failed. Choose a new file."); } };
            dialog.Controls.Add(trust); dialog.Controls.Add(copy); dialog.Controls.Add(box);
            dialog.ShowDialog();
        }
        catch { MessageBox.Show("Could not read the configured HTTPS identity."); }
        finally { working = false; Update(); }
    }

    async Task RenewCertificate()
    {
        if (working || backend is { HasExited: false } || !File.Exists(ConfigPath)) return;
        working = true; Update();
        try
        {
            using var dialog = new Form { Text = "KidOnTrack — replace TLS certificate", Width = 680, Height = 290,
                StartPosition = FormStartPosition.CenterScreen };
            var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2,
                Padding = new Padding(12), AutoScroll = true };
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            var warning = new Label { Text = "The server is stopped. Its address, accounts and data will not change. "
                + "A new issuer must be trusted on every device before reconnecting.", AutoSize = true, MaximumSize = new Size(620,0) };
            layout.Controls.Add(warning); layout.SetColumnSpan(warning,2);
            var fields = new Dictionary<string,TextBox>();
            foreach (var name in new[] {"certificate","key"})
            {
                var field = new TextBox { Dock = DockStyle.Top,
                    PlaceholderText = name == "certificate" ? "New server certificate PEM" : "Matching private key PEM" };
                fields[name] = field; layout.Controls.Add(field);
                var browse = new Button { Text = "Browse…", AutoSize = true };
                browse.Click += (_, _) => {
                    using var picker = new OpenFileDialog { Filter = "PEM files (*.pem)|*.pem|All files (*.*)|*.*", CheckFileExists = true };
                    if (picker.ShowDialog(dialog) == DialogResult.OK) field.Text = picker.FileName;
                };
                layout.Controls.Add(browse);
            }
            var generate = new Button { Text = "Generate replacement identity", AutoSize = true };
            layout.Controls.Add(generate); layout.SetColumnSpan(generate,2);
            var apply = new Button { Text = "Apply replacement", AutoSize = true, DialogResult = DialogResult.OK };
            layout.Controls.Add(apply); layout.SetColumnSpan(apply,2);
            bool generating = false;
            dialog.FormClosing += (_, e) => { if (generating) e.Cancel = true; };
            generate.Click += async (_, _) =>
            {
                if (generating || MessageBox.Show(dialog,
                    "This generates a new public issuer. All devices must explicitly trust it; remove the old issuer when no longer needed. Continue?",
                    "KidOnTrack",MessageBoxButtons.YesNo,MessageBoxIcon.Warning) != DialogResult.Yes) return;
                generating = true; generate.Enabled = false; apply.Enabled = false;
                try
                {
                    var info = await BackendJson("prepare-renewal");
                    fields["certificate"].Text = info["certificate"]; fields["key"].Text = info["key"];
                    try { ExportTrust(info,dialog); }
                    catch { MessageBox.Show(dialog,"Public certificate export failed; you can export it after applying."); }
                }
                catch { MessageBox.Show(dialog,"Unable to generate the replacement identity."); }
                finally { generating = false; generate.Enabled = true; apply.Enabled = true; }
            };
            dialog.Controls.Add(layout);
            if (dialog.ShowDialog() != DialogResult.OK) return;
            if (MessageBox.Show("Apply the selected certificate and key? Keep the previous pair for rollback.",
                "KidOnTrack",MessageBoxButtons.YesNo,MessageBoxIcon.Warning) != DialogResult.Yes) return;
            var result = await BackendJson("replace-tls",fields.ToDictionary(x=>x.Key,x=>x.Value.Text));
            var message = result["changed"] == "yes"
                ? "Certificate replaced. Previous configuration saved at:\n"+result["previous_config"]
                : "The selected paths are already configured.";
            MessageBox.Show(message+"\nStart the server after configuring device trust.");
        }
        catch { MessageBox.Show("Replacement refused. The existing configuration was not intentionally reset."); }
        finally { working = false; Update(); }
    }

    async Task Setup()
    {
        if (working || File.Exists(ConfigPath)) return;
        using var dialog = new Form { Text = "KidOnTrack — first setup", Width = 650, Height = 620, StartPosition = FormStartPosition.CenterScreen };
        var grid = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, Padding = new Padding(12), AutoScroll = true };
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 180));
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        var entries = new Dictionary<string, TextBox>();
        foreach (var field in new[] {
            ("origin", "Trusted HTTPS address", "https://localhost:8443"),
            ("bind", "Private bind IP", "127.0.0.1"),
            ("certificate", "TLS certificate PEM path", ""),
            ("key", "TLS private key PEM path", ""),
            ("username", "Parent username", "admin"), ("name", "Parent name", "Parent"),
            ("password", "Password (12+ characters)", ""), ("confirm", "Confirm password", "") })
        {
            var box = new TextBox { Text = field.Item3, Dock = DockStyle.Top, UseSystemPasswordChar = field.Item1 is "password" or "confirm" };
            entries[field.Item1] = box;
            grid.Controls.Add(new Label { Text = field.Item2, AutoSize = true });
            if (field.Item1 is "certificate" or "key")
            {
                var panel = new TableLayoutPanel { Dock = DockStyle.Top, ColumnCount = 2, AutoSize = true };
                panel.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
                panel.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
                var browse = new Button { Text = "Browse…", AutoSize = true };
                browse.Click += (_, _) => {
                    using var picker = new OpenFileDialog { Filter = "PEM files (*.pem)|*.pem|All files (*.*)|*.*", CheckFileExists = true };
                    if (picker.ShowDialog(dialog) == DialogResult.OK) box.Text = picker.FileName;
                };
                panel.Controls.Add(box); panel.Controls.Add(browse); grid.Controls.Add(panel);
            }
            else grid.Controls.Add(box);
        }
        var addresses = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Dock = DockStyle.Top };
        addresses.Items.Add("This computer only (loopback)");
        addresses.Items.AddRange(PrivateLanAddresses());
        addresses.SelectedIndex = 0;
        addresses.SelectedIndexChanged += (_, _) => {
            var address = addresses.SelectedIndex <= 0 ? "127.0.0.1" : addresses.SelectedItem!.ToString()!;
            entries["bind"].Text = address;
            entries["origin"].Text = "https://" + (addresses.SelectedIndex <= 0 ? "localhost" : address) + ":8443";
        };
        grid.Controls.Add(new Label { Text = "Choose local network", AutoSize = true });
        grid.Controls.Add(addresses);
        var warning = new Label { Text = "Select a local address and generate a local certificate or select existing PEM files. Trust must be configured on each client; no automatic trust, firewall or router changes are made.", AutoSize = true, MaximumSize = new Size(500, 0) };
        grid.Controls.Add(warning); grid.SetColumnSpan(warning, 2);
        var prepare = new Button { Text = "Generate local certificate", AutoSize = true };
        grid.Controls.Add(prepare); grid.SetColumnSpan(prepare, 2);
        var confirm = new Button { Text = "Create first parent", DialogResult = DialogResult.OK, AutoSize = true };
        grid.Controls.Add(confirm); grid.SetColumnSpan(confirm, 2);
        bool preparing = false;
        dialog.FormClosing += (_, e) => { if (preparing) e.Cancel = true; };
        prepare.Click += async (_, _) =>
        {
            if (preparing || MessageBox.Show(dialog,
                "Generate a new local server identity? Device trust must be configured explicitly. "
                + "Keep the same server address; a new identity will require new device trust. No trust store is modified.",
                "KidOnTrack", MessageBoxButtons.YesNo, MessageBoxIcon.Warning) != DialogResult.Yes) return;
            preparing = true; confirm.Enabled = false; prepare.Enabled = false; addresses.Enabled = false;
            entries["origin"].Enabled = false; entries["bind"].Enabled = false;
            try
            {
                var info = await BackendJson("prepare-tls", new() {
                    ["origin"] = entries["origin"].Text, ["bind"] = entries["bind"].Text });
                entries["certificate"].Text = info["certificate"];
                entries["key"].Text = info["key"];
                try { ExportTrust(info, dialog); }
                catch { MessageBox.Show(dialog, "Certificate generated; export failed. Retry from connection details after setup."); }
            }
            catch { MessageBox.Show(dialog, "Certificate generation refused. Check the private address and profile permissions."); }
            finally {
                preparing = false; confirm.Enabled = true; prepare.Enabled = true; addresses.Enabled = true;
                entries["origin"].Enabled = true; entries["bind"].Enabled = true;
            }
        };
        dialog.AcceptButton = confirm; dialog.Controls.Add(grid);
        if (dialog.ShowDialog() != DialogResult.OK) return;
        if (entries["password"].Text != entries["confirm"].Text) { MessageBox.Show("Passwords do not match."); return; }
        working = true; Update();
        try
        {
            using var process = Launch("init");
            var payload = entries.Where(x => x.Key != "confirm").ToDictionary(x => x.Key, x => x.Value.Text);
            await process.StandardInput.WriteLineAsync(JsonSerializer.Serialize(payload));
            process.StandardInput.Close();
            entries["password"].Clear(); entries["confirm"].Clear(); payload.Clear();
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(60));
            await process.WaitForExitAsync(timeout.Token);
            if (process.ExitCode != 0) throw new InvalidOperationException();
        }
        catch { MessageBox.Show("Setup refused. Check the trusted certificate, private address and existing profile. Existing data was not reset."); }
        finally { working = false; Update(); }
        if (File.Exists(ConfigPath)) await Start();
    }

    async Task ToggleAnnouncement()
    {
        if (working || backend is not { HasExited: false }) return;
        if (announcer is { HasExited: false }) { await StopAnnouncement(); Update(); return; }
        if (MessageBox.Show("Show the server address on the local network for two minutes? "
            + "No account, invitation or family information is advertised. Clients must still verify HTTPS.",
            "KidOnTrack", MessageBoxButtons.YesNo, MessageBoxIcon.Information) != DialogResult.Yes) return;
        working = true; Update();
        try
        {
            announcer?.Dispose();
            announcer = Launch("announce-lan");
            await Task.Delay(750);
            if (announcer.HasExited) throw new InvalidOperationException();
        }
        catch { MessageBox.Show("Discovery unavailable. Use the private IPv4 address or invitation link."); }
        finally { working = false; Update(); }
    }

    async Task StopAnnouncement()
    {
        var process = announcer;
        announcer = null;
        if (process is null) return;
        try
        {
            if (!process.HasExited)
            {
                process.StandardInput.Close();
                using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(5));
                try { await process.WaitForExitAsync(timeout.Token); }
                catch (OperationCanceledException) { if (!process.HasExited) process.Kill(entireProcessTree: true); }
            }
        }
        catch { /* The advertisement also expires independently. */ }
        finally { process.Dispose(); }
    }

    async Task Start()
    {
        if (working || backend is { HasExited: false }) return;
        working = true; Update();
        try
        {
            backend?.Dispose();
            ready = false;
            backend = Launch("serve");
            await Task.Delay(750);
            if (backend.HasExited) throw new InvalidOperationException();
        }
        catch { MessageBox.Show("Unable to start KidOnTrack. Check the server configuration."); }
        finally { working = false; Update(); }
        await Probe();
    }

    async Task Stop()
    {
        if (working || backend is null) return;
        working = true; Update();
        try
        {
            await StopAnnouncement();
            if (!backend.HasExited)
            {
                await backend.StandardInput.WriteLineAsync("stop");
                backend.StandardInput.Close();
                using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(10));
                try { await backend.WaitForExitAsync(timeout.Token); }
                catch (OperationCanceledException) { if (!backend.HasExited) backend.Kill(entireProcessTree: true); }
            }
        }
        catch { MessageBox.Show("Server shutdown needs verification."); }
        finally { backend.Dispose(); backend = null; ready = false; working = false; Update(); }
    }

    void OpenBrowser()
    {
        try
        {
            if (!ready) throw new InvalidOperationException();
            Process.Start(new ProcessStartInfo(ConfiguredOrigin().AbsoluteUri) { UseShellExecute = true });
        }
        catch { MessageBox.Show("Complete the HTTPS setup first."); }
    }
}
