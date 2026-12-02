using System.Diagnostics;
using System.Text.Json;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using Microsoft.Win32;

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
    readonly ToolStripMenuItem autostart = new("Start with Windows");
    readonly ToolStripMenuItem exit = new("Exit");
    readonly System.Windows.Forms.Timer monitor = new() { Interval = 3000 };
    static readonly HttpClient health = new(new HttpClientHandler { AllowAutoRedirect = false, UseProxy = false }) { Timeout = TimeSpan.FromSeconds(2), MaxResponseContentBufferSize = 4096 };
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    const string RunName = "KidOnTrack.Server";
    bool checking, ready;
    Process? backend;
    bool working;
    string BackendPath => Path.Combine(AppContext.BaseDirectory, "KidOnTrack.Backend", "KidOnTrack.Backend.exe");
    string ConfigPath => Path.Combine(profile, "config.json");

    public TrayHost()
    {
        icon.ContextMenuStrip = new ContextMenuStrip();
        icon.ContextMenuStrip.Items.AddRange([status, new ToolStripSeparator(), open, setup, start, stop, autostart, new ToolStripSeparator(), exit]);
        setup.Click += async (_, _) => await Setup();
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
        if (checking || working || backend is not { HasExited: false }) return;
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
                success = result.RootElement.GetProperty("status").GetString() == "ok"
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

    Process Launch(string argument)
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
        process.BeginOutputReadLine();
        process.BeginErrorReadLine();
        return process;
    }

    async Task Setup()
    {
        if (working || File.Exists(ConfigPath)) return;
        using var dialog = new Form { Text = "KidOnTrack — first setup", Width = 650, Height = 560, StartPosition = FormStartPosition.CenterScreen };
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
        var warning = new Label { Text = "Select a local address and matching certificate/key. Trust must be configured on each client; no automatic certificate, firewall or router changes are made.", AutoSize = true, MaximumSize = new Size(500, 0) };
        grid.Controls.Add(warning); grid.SetColumnSpan(warning, 2);
        var confirm = new Button { Text = "Create first parent", DialogResult = DialogResult.OK, AutoSize = true };
        grid.Controls.Add(confirm); grid.SetColumnSpan(confirm, 2);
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
