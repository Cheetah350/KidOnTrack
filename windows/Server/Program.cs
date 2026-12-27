using System.Diagnostics;
using System.Text.Json;
using System.Text;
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
    readonly NotifyIcon icon = new() { Icon = SystemIcons.Application, Visible = true, Text = NativeText.Get("server_title") };
    readonly string profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KidOnTrack", "Server");
    readonly ToolStripMenuItem status = new(NativeText.Get("server_stopped")) { Enabled = false };
    readonly ToolStripMenuItem start = new(NativeText.Get("server_start"));
    readonly ToolStripMenuItem stop = new(NativeText.Get("server_stop"));
    readonly ToolStripMenuItem open = new(NativeText.Get("server_open"));
    readonly ToolStripMenuItem setup = new(NativeText.Get("server_setup"));
    readonly ToolStripMenuItem connection = new(NativeText.Get("server_connection"));
    readonly ToolStripMenuItem renew = new(NativeText.Get("server_replace"));
    readonly ToolStripMenuItem announce = new(NativeText.Get("server_announce"));
    readonly ToolStripMenuItem autostart = new(NativeText.Get("server_autostart"));
    readonly ToolStripMenuItem exit = new(NativeText.Get("server_exit"));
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
        status.Text = running ? (ready ? NativeText.Get("server_ready") : NativeText.Get("server_not_ready")) : NativeText.Get("server_stopped");
        setup.Enabled = !working && !File.Exists(ConfigPath) && !running;
        connection.Enabled = !working && File.Exists(ConfigPath);
        renew.Enabled = !working && !running && File.Exists(ConfigPath);
        bool advertising = announcer is { HasExited: false };
        announce.Enabled = !working && running;
        announce.Text = advertising ? NativeText.Get("server_stop_announce") : NativeText.Get("server_announce");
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
        catch { MessageBox.Show(NativeText.Get("server_autostart_failed")); }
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
        var message = NativeText.Format("server_trust_warning", expected, info["expires"]);
        if (MessageBox.Show(owner, message, NativeText.Get("server_trust_title"), MessageBoxButtons.YesNo,
            MessageBoxIcon.Warning) != DialogResult.Yes) return;
        using var picker = new SaveFileDialog { Filter = NativeText.Get("server_cert_filter"),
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
            using var png = info.TryGetValue("qr_png", out var encoded)
                ? new MemoryStream(Convert.FromBase64String(encoded)) : null;
            using var qr = png is null ? null : Image.FromStream(png, false, true);
            using var dialog = new Form { Text = NativeText.Get("server_connection_title"), Width = 580, Height = 210,
                StartPosition = FormStartPosition.CenterScreen };
            var box = new TextBox { Dock = DockStyle.Top, ReadOnly = true, Text = url };
            var copy = new Button { Dock = DockStyle.Top, Text = NativeText.Get("server_copy_address"), AutoSize = true };
            copy.Click += (_, _) => { try { Clipboard.SetText(url); } catch { } };
            var trust = new Button { Dock = DockStyle.Top, Text = NativeText.Get("server_export_cert"),
                Enabled = info.ContainsKey("trust"), AutoSize = true };
            trust.Click += (_, _) => { try { ExportTrust(info, dialog); } catch { MessageBox.Show(dialog,NativeText.Get("server_export_failed")); } };
            if (qr is not null)
            {
                dialog.Height = 665;
                var picture = new PictureBox { Dock = DockStyle.Fill, BackColor = Color.White, Image = qr,
                    SizeMode = PictureBoxSizeMode.CenterImage, AccessibleName = "KidOnTrack QR" };
                dialog.Controls.Add(picture);
                dialog.Controls.Add(new TextBox { Dock = DockStyle.Bottom, ReadOnly = true, Text = info["sha256"] });
            }
            dialog.Controls.Add(trust); dialog.Controls.Add(copy); dialog.Controls.Add(box);
            dialog.ShowDialog();
        }
        catch { MessageBox.Show(NativeText.Get("server_identity_failed")); }
        finally { working = false; Update(); }
    }

    async Task RenewCertificate()
    {
        if (working || backend is { HasExited: false } || !File.Exists(ConfigPath)) return;
        working = true; Update();
        try
        {
            using var dialog = new Form { Text = NativeText.Get("server_replace_title"), Width = 680, Height = 290,
                StartPosition = FormStartPosition.CenterScreen };
            var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2,
                Padding = new Padding(12), AutoScroll = true };
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            var warning = new Label { Text = NativeText.Get("server_renew_warning"), AutoSize = true, MaximumSize = new Size(620,0) };
            layout.Controls.Add(warning); layout.SetColumnSpan(warning,2);
            var fields = new Dictionary<string,TextBox>();
            foreach (var name in new[] {"certificate","key"})
            {
                var field = new TextBox { Dock = DockStyle.Top,
                    PlaceholderText = name == "certificate" ? NativeText.Get("server_new_cert") : NativeText.Get("server_matching_key") };
                fields[name] = field; layout.Controls.Add(field);
                var browse = new Button { Text = NativeText.Get("server_browse"), AutoSize = true };
                browse.Click += (_, _) => {
                    using var picker = new OpenFileDialog { Filter = NativeText.Get("server_pem_filter"), CheckFileExists = true };
                    if (picker.ShowDialog(dialog) == DialogResult.OK) field.Text = picker.FileName;
                };
                layout.Controls.Add(browse);
            }
            var generate = new Button { Text = NativeText.Get("server_generate_replacement"), AutoSize = true };
            layout.Controls.Add(generate); layout.SetColumnSpan(generate,2);
            var apply = new Button { Text = NativeText.Get("server_apply_replacement"), AutoSize = true, DialogResult = DialogResult.OK };
            layout.Controls.Add(apply); layout.SetColumnSpan(apply,2);
            bool generating = false;
            dialog.FormClosing += (_, e) => { if (generating) e.Cancel = true; };
            generate.Click += async (_, _) =>
            {
                if (generating || MessageBox.Show(dialog,
                    NativeText.Get("server_new_issuer"),
                    "KidOnTrack",MessageBoxButtons.YesNo,MessageBoxIcon.Warning) != DialogResult.Yes) return;
                generating = true; generate.Enabled = false; apply.Enabled = false;
                try
                {
                    var info = await BackendJson("prepare-renewal");
                    fields["certificate"].Text = info["certificate"]; fields["key"].Text = info["key"];
                    try { ExportTrust(info,dialog); }
                    catch { MessageBox.Show(dialog,NativeText.Get("server_export_later")); }
                }
                catch { MessageBox.Show(dialog,NativeText.Get("server_generation_failed")); }
                finally { generating = false; generate.Enabled = true; apply.Enabled = true; }
            };
            dialog.Controls.Add(layout);
            if (dialog.ShowDialog() != DialogResult.OK) return;
            if (MessageBox.Show(NativeText.Get("server_apply_confirm"),
                "KidOnTrack",MessageBoxButtons.YesNo,MessageBoxIcon.Warning) != DialogResult.Yes) return;
            var result = await BackendJson("replace-tls",fields.ToDictionary(x=>x.Key,x=>x.Value.Text));
            var message = result["changed"] == "yes"
                ? NativeText.Format("server_replaced", result["previous_config"])
                : NativeText.Get("server_already_configured");
            MessageBox.Show(message+NativeText.Get("server_start_after_trust"));
        }
        catch { MessageBox.Show(NativeText.Get("server_replace_refused")); }
        finally { working = false; Update(); }
    }

    async Task Setup()
    {
        if (working || File.Exists(ConfigPath)) return;
        using var dialog = new Form { Text = NativeText.Get("server_setup_title"), Width = 690, Height = 680,
            MinimumSize = new Size(460, 450), StartPosition = FormStartPosition.CenterScreen };
        var grid = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2,
            Padding = new Padding(16), AutoScroll = true };
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 190));
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        void Row(Control control)
        {
            grid.Controls.Add(control);
            grid.SetColumnSpan(control, 2);
        }
        Label Caption(string text) => new Label { Text = text, AutoSize = true,
            MaximumSize = new Size(580, 0), Margin = new Padding(3, 10, 3, 5) };
        var entries = new Dictionary<string, TextBox>();
        var advancedFields = new List<Control>();
        void Field(string key, string label, string value = "", bool advanced = false)
        {
            var box = new TextBox { Text = value, Dock = DockStyle.Top,
                UseSystemPasswordChar = key is "password" or "confirm", AccessibleName = label };
            entries[key] = box;
            var caption = new Label { Text = label, AutoSize = true, MaximumSize = new Size(175, 0) };
            Control field = box;
            if (key is "certificate" or "key")
            {
                var panel = new TableLayoutPanel { Dock = DockStyle.Top, ColumnCount = 2, AutoSize = true };
                panel.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
                panel.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
                var browse = new Button { Text = NativeText.Get("server_browse"), AutoSize = true };
                browse.Click += (_, _) => {
                    using var picker = new OpenFileDialog { Filter = NativeText.Get("server_pem_filter"), CheckFileExists = true };
                    if (picker.ShowDialog(dialog) == DialogResult.OK) box.Text = picker.FileName;
                };
                panel.Controls.Add(box); panel.Controls.Add(browse); field = panel;
            }
            grid.Controls.Add(caption); grid.Controls.Add(field);
            if (advanced) { advancedFields.Add(caption); advancedFields.Add(field); }
        }

        // A first PC starts on loopback. LAN and custom PEM files stay opt-in.
        Row(Caption(NativeText.Get("server_setup_warning")));
        var addresses = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Dock = DockStyle.Top,
            AccessibleName = NativeText.Get("server_network") };
        addresses.Items.Add(NativeText.Get("server_loopback"));
        addresses.Items.AddRange(PrivateLanAddresses());
        addresses.SelectedIndex = 0;
        grid.Controls.Add(new Label { Text = NativeText.Get("server_network"), AutoSize = true });
        grid.Controls.Add(addresses);
        var advanced = new CheckBox { Text = NativeText.Get("server_advanced"), AutoSize = true };
        Row(advanced);
        Field("origin", NativeText.Get("server_origin"), "https://localhost:8443", true);
        Field("bind", NativeText.Get("server_bind"), "127.0.0.1", true);
        Field("certificate", NativeText.Get("server_cert_path"), advanced: true);
        Field("key", NativeText.Get("server_key_path"), advanced: true);
        foreach (var control in advancedFields) control.Visible = false;
        advanced.CheckedChanged += (_, _) => {
            foreach (var control in advancedFields) control.Visible = advanced.Checked;
        };
        var prepare = new Button { Text = NativeText.Get("server_generate"), AutoSize = true };
        Row(prepare);
        var guidance = Caption("");
        Row(guidance);
        void ShowEndpoint()
        {
            var readyForSetup = entries["certificate"].TextLength > 0 && entries["key"].TextLength > 0;
            var auto = addresses.SelectedIndex > 0 && !advanced.Checked;
            prepare.Visible = !auto;
            guidance.Text = NativeText.Format(readyForSetup ? "server_identity_selected" :
                auto ? "server_identity_automatic" : "server_identity_needed",
                entries["origin"].Text);
        }
        advanced.CheckedChanged += (_, _) => ShowEndpoint();
        entries["certificate"].TextChanged += (_, _) => ShowEndpoint();
        entries["key"].TextChanged += (_, _) => ShowEndpoint();
        foreach (var key in new[] { "origin", "bind" })
            entries[key].TextChanged += (_, _) => {
                // A certificate selected for an earlier endpoint may no longer match.
                entries["certificate"].Clear(); entries["key"].Clear(); ShowEndpoint();
            };
        addresses.SelectedIndexChanged += (_, _) => {
            var address = addresses.SelectedIndex <= 0 ? "127.0.0.1" : addresses.SelectedItem!.ToString()!;
            entries["bind"].Text = address;
            entries["origin"].Text = "https://" + (addresses.SelectedIndex <= 0 ? "localhost" : address) + ":8443";
        };
        ShowEndpoint();
        Field("username", NativeText.Get("server_parent_user"), "admin");
        Field("name", NativeText.Get("server_parent_name"), "Parent");
        Field("password", NativeText.Get("server_password"));
        Field("confirm", NativeText.Get("server_confirm_password"));
        var startAtLogin = new CheckBox { Text = NativeText.Get("server_autostart"), AutoSize = true };
        Row(startAtLogin);
        var confirm = new Button { Text = NativeText.Get("server_create_parent"), DialogResult = DialogResult.OK, AutoSize = true };
        Row(confirm);
        bool preparing = false;
        dialog.FormClosing += (_, e) => {
            if (preparing) { e.Cancel = true; return; }
            if (dialog.DialogResult != DialogResult.OK) return;
            void Reject(Control control, string message)
            {
                e.Cancel = true;
                MessageBox.Show(dialog, message, dialog.Text, MessageBoxButtons.OK, MessageBoxIcon.Information);
                control.Focus();
            }
            if ((advanced.Checked || addresses.SelectedIndex <= 0) &&
                (entries["certificate"].TextLength == 0 || entries["key"].TextLength == 0))
                Reject(prepare, guidance.Text);
            else if (!System.Text.RegularExpressions.Regex.IsMatch(entries["username"].Text, @"^[A-Za-z0-9_.-]{3,40}\z"))
                Reject(entries["username"], NativeText.Get("server_username_format"));
            else if (entries["name"].Text.Trim().EnumerateRunes().Count() is < 1 or > 60)
                Reject(entries["name"], NativeText.Get("server_name_format"));
            else if (entries["password"].Text.EnumerateRunes().Count() is < 12 or > 128)
                Reject(entries["password"], NativeText.Get("server_password_format"));
            else if (entries["password"].Text != entries["confirm"].Text)
                Reject(entries["confirm"], NativeText.Get("server_password_mismatch"));
        };
        prepare.Click += async (_, _) =>
        {
            if (preparing || MessageBox.Show(dialog,
                NativeText.Get("server_generate_confirm"),
                "KidOnTrack", MessageBoxButtons.YesNo, MessageBoxIcon.Warning) != DialogResult.Yes) return;
            preparing = true; confirm.Enabled = false; prepare.Enabled = false; addresses.Enabled = false;
            advanced.Enabled = false;
            foreach (var control in advancedFields) control.Enabled = false;
            try
            {
                var info = await BackendJson("prepare-tls", new() {
                    ["origin"] = entries["origin"].Text, ["bind"] = entries["bind"].Text });
                entries["certificate"].Text = info["certificate"];
                entries["key"].Text = info["key"];
                try { ExportTrust(info, dialog); }
                catch { MessageBox.Show(dialog, NativeText.Get("server_generated_export_failed")); }
            }
            catch { MessageBox.Show(dialog, NativeText.Get("server_generate_refused")); }
            finally {
                preparing = false; confirm.Enabled = true; prepare.Enabled = true; addresses.Enabled = true;
                advanced.Enabled = true;
                foreach (var control in advancedFields) control.Enabled = true;
            }
        };
        dialog.AcceptButton = confirm; dialog.Controls.Add(grid);
        if (dialog.ShowDialog() != DialogResult.OK) return;
        working = true; Update();
        try
        {
            if (!advanced.Checked && addresses.SelectedIndex > 0 &&
                (entries["certificate"].TextLength == 0 || entries["key"].TextLength == 0))
            {
                var info = await BackendJson("prepare-tls", new() {
                    ["origin"] = entries["origin"].Text, ["bind"] = entries["bind"].Text });
                entries["certificate"].Text = info["certificate"];
                entries["key"].Text = info["key"];
            }
            using var process = Launch("init");
            var payload = entries.Where(x => x.Key != "confirm").ToDictionary(x => x.Key, x => x.Value.Text);
            await process.StandardInput.WriteLineAsync(JsonSerializer.Serialize(payload));
            process.StandardInput.Close();
            entries["password"].Clear(); entries["confirm"].Clear(); payload.Clear();
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(60));
            await process.WaitForExitAsync(timeout.Token);
            if (process.ExitCode != 0) throw new InvalidOperationException();
            if (startAtLogin.Checked && !IsAutostartEnabled()) ToggleAutostart();
        }
        catch { MessageBox.Show(NativeText.Get("server_setup_refused")); }
        finally { working = false; Update(); }
        if (File.Exists(ConfigPath))
        {
            await Start();
            if (addresses.SelectedIndex > 0 && !advanced.Checked) await ConnectionDetails();
        }
    }

    async Task ToggleAnnouncement()
    {
        if (working || backend is not { HasExited: false }) return;
        if (announcer is { HasExited: false }) { await StopAnnouncement(); Update(); return; }
        if (MessageBox.Show(NativeText.Get("server_announce_confirm"),
            "KidOnTrack", MessageBoxButtons.YesNo, MessageBoxIcon.Information) != DialogResult.Yes) return;
        working = true; Update();
        try
        {
            announcer?.Dispose();
            announcer = Launch("announce-lan");
            await Task.Delay(750);
            if (announcer.HasExited) throw new InvalidOperationException();
        }
        catch { MessageBox.Show(NativeText.Get("server_discovery_failed")); }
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
        catch { MessageBox.Show(NativeText.Get("server_start_failed")); }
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
        catch { MessageBox.Show(NativeText.Get("server_stop_verify")); }
        finally { backend.Dispose(); backend = null; ready = false; working = false; Update(); }
    }

    void OpenBrowser()
    {
        try
        {
            if (!ready) throw new InvalidOperationException();
            Process.Start(new ProcessStartInfo(ConfiguredOrigin().AbsoluteUri) { UseShellExecute = true });
        }
        catch { MessageBox.Show(NativeText.Get("server_https_first")); }
    }
}
