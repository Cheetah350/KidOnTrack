using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using System.Text.RegularExpressions;

internal static class Program
{
    [STAThread]
    static void Main()
    {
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
        refresh.Click += (_, _) => view.Reload();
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
                core.NavigationStarting += (_, e) => { if (!Allowed(e.Uri)) e.Cancel = true; };
                core.FrameNavigationStarting += (_, e) => { if (!Allowed(e.Uri)) e.Cancel = true; };
                core.NewWindowRequested += (_, e) => e.Handled = true;
                core.ServerCertificateErrorDetected += (_, e) => e.Action = CoreWebView2ServerCertificateErrorAction.Cancel;
                core.NavigationCompleted += (_, e) =>
                    status.Text = e.IsSuccess ? "KidOnTrack" : "Server unreachable or certificate invalid. Retry when connected.";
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
        return origin is not null && Uri.TryCreate(address, UriKind.Absolute, out var uri)
            && uri.Scheme == "https" && uri.UserInfo.Length == 0
            && string.Equals(uri.GetLeftPart(UriPartial.Authority), origin.GetLeftPart(UriPartial.Authority), StringComparison.OrdinalIgnoreCase);
    }

    async Task Connect()
    {
        if (view.CoreWebView2 is null) return;
        if (origin is not null) { status.Text = "Forget the current server before associating another one."; return; }
        using var dialog = new Form { Text = "Associate KidOnTrack", Width = 530, Height = 155, StartPosition = FormStartPosition.CenterParent };
        var box = new TextBox { Dock = DockStyle.Top, PlaceholderText = "HTTPS address or invitation link" };
        var button = new Button { Text = "Connect", Dock = DockStyle.Bottom, DialogResult = DialogResult.OK };
        dialog.Controls.Add(box); dialog.Controls.Add(button); dialog.AcceptButton = button;
        if (dialog.ShowDialog(this) != DialogResult.OK) return;
        var uri = Parse(box.Text);
        if (uri is null) { status.Text = "Use a trusted HTTPS address or an invitation link."; return; }
        origin = new Uri(uri.GetLeftPart(UriPartial.Authority));
        await File.WriteAllTextAsync(AddressFile, origin.GetLeftPart(UriPartial.Authority));
        // The one-time invitation fragment is not persisted in the settings.
        view.CoreWebView2.Navigate(uri.AbsoluteUri);
    }

    async Task Forget()
    {
        if (view.CoreWebView2 is null) return;
        if (MessageBox.Show(this, "Clear local data, including any unsynchronized changes?", "KidOnTrack", MessageBoxButtons.YesNo, MessageBoxIcon.Warning) != DialogResult.Yes) return;
        try
        {
            view.CoreWebView2.Navigate("about:blank");
            await view.CoreWebView2.Profile.ClearBrowsingDataAsync(CoreWebView2BrowsingDataKinds.AllProfile);
            if (File.Exists(AddressFile)) File.Delete(AddressFile);
            origin = null; status.Text = "Local data cleared";
        }
        catch { status.Text = "Unable to clear local data. Do not associate a new account."; }
    }
}
