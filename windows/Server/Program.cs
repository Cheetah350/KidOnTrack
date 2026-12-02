using System.Diagnostics;
using System.Text.Json;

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
    readonly ToolStripMenuItem exit = new("Exit");
    Process? backend;
    bool working;
    string BackendPath => Path.Combine(AppContext.BaseDirectory, "KidOnTrack.Backend", "KidOnTrack.Backend.exe");
    string ConfigPath => Path.Combine(profile, "config.json");

    public TrayHost()
    {
        icon.ContextMenuStrip = new ContextMenuStrip();
        icon.ContextMenuStrip.Items.AddRange([status, new ToolStripSeparator(), open, setup, start, stop, new ToolStripSeparator(), exit]);
        setup.Click += async (_, _) => await Setup();
        start.Click += async (_, _) => await Start();
        stop.Click += async (_, _) => await Stop();
        open.Click += (_, _) => OpenBrowser();
        exit.Click += async (_, _) => { await Stop(); icon.Visible = false; icon.Dispose(); ExitThread(); };
        icon.DoubleClick += (_, _) => OpenBrowser();
        Update();
        if (File.Exists(ConfigPath)) _ = Start();
        else _ = Setup();
    }

    void Update()
    {
        bool running = backend is { HasExited: false };
        status.Text = running ? "Server process running (HTTPS must be trusted)" : "Stopped";
        setup.Enabled = !working && !File.Exists(ConfigPath) && !running;
        start.Enabled = !working && File.Exists(ConfigPath) && !running;
        stop.Enabled = !working && running;
        open.Enabled = !working && running;
        exit.Enabled = !working;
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
        using var dialog = new Form { Text = "KidOnTrack — first setup", Width = 580, Height = 410, StartPosition = FormStartPosition.CenterScreen };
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
            grid.Controls.Add(box);
        }
        var warning = new Label { Text = "A certificate trusted by every client is required. No firewall or router changes are made.", AutoSize = true, MaximumSize = new Size(500, 0) };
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
            backend = Launch("serve");
            await Task.Delay(750);
            if (backend.HasExited) throw new InvalidOperationException();
        }
        catch { MessageBox.Show("Unable to start KidOnTrack. Check the server configuration."); }
        finally { working = false; Update(); }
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
        finally { backend.Dispose(); backend = null; working = false; Update(); }
    }

    void OpenBrowser()
    {
        try
        {
            using var config = JsonDocument.Parse(File.ReadAllText(ConfigPath));
            var value = config.RootElement.GetProperty("origin").GetString();
            if (!Uri.TryCreate(value, UriKind.Absolute, out var uri) || uri.Scheme != "https"
                || uri.UserInfo.Length != 0 || uri.AbsolutePath != "/" || uri.Query.Length != 0 || uri.Fragment.Length != 0)
                throw new InvalidOperationException();
            Process.Start(new ProcessStartInfo(uri.AbsoluteUri) { UseShellExecute = true });
        }
        catch { MessageBox.Show("Complete the HTTPS setup first."); }
    }
}
