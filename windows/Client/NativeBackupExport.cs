using System.Globalization;
using System.Net;
using System.Net.Http;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using KidOnTrack.Verification;
using Microsoft.Web.WebView2.Core;

// Only attached to the independently verified WebView2 shell. The browser
// cookie stays native; no path, URL, session token or bytes cross the bridge.
internal sealed class NativeBackupExport
{
    const string Cookie = "myroutine_session";
    const string Route = "/api/backup/export";
    const long MaxId = 9007199254740991L;
    static readonly HttpClient Http = new(new HttpClientHandler {
        AllowAutoRedirect = false, UseCookies = false, UseProxy = false,
        AutomaticDecompression = DecompressionMethods.None
    }) { Timeout = Timeout.InfiniteTimeSpan };
    readonly Form owner;
    readonly CoreWebView2 core;
    readonly string profile;
    readonly Func<Uri?> origin;
    bool committed, closed;
    long epoch;
    Job? job;

    sealed class Job(long id, long userId, Uri origin, long epoch)
    {
        public readonly long Id = id, UserId = userId, Epoch = epoch;
        public readonly Uri Origin = origin;
        public readonly CancellationTokenSource Stop = new(TimeSpan.FromMinutes(15));
        public string? Session;
    }
    sealed class Unauthorized : IOException { }

    internal NativeBackupExport(Form owner, CoreWebView2 core, string profile, Func<Uri?> origin)
    {
        this.owner = owner; this.core = core; this.profile = profile; this.origin = origin;
        core.WebMessageReceived += Receive;
    }

    internal void NavigationStarting() { committed = false; epoch++; job?.Stop.Cancel(); }
    internal void NavigationCompleted() { if (!closed) committed = true; }
    internal void Close() { closed = true; NavigationStarting(); core.WebMessageReceived -= Receive; }

    bool Root(string address, Uri server) =>
        Uri.TryCreate(address, UriKind.Absolute, out var uri) && uri.AbsolutePath == "/" && uri.Query.Length == 0 &&
        NativeShellRoute.Decide(server, address, "GET", true).Action == NativeShellRoute.Kind.Signed;

    bool Current(Job j) => !closed && committed && !owner.IsDisposed && job == j && !j.Stop.IsCancellationRequested &&
        epoch == j.Epoch && origin() == j.Origin && Root(core.Source, j.Origin);

    async Task<string?> ReadSession(Uri server, CancellationToken cancellation)
    {
        var cookies = (await core.CookieManager.GetCookiesAsync(server.AbsoluteUri).WaitAsync(cancellation)).Where(c => c.Name == Cookie).ToArray();
        if (cookies.Length == 0) return null;
        if (cookies.Length != 1) throw new IOException("Ambiguous session");
        var c = cookies[0];
        if (!c.IsSecure || !c.IsHttpOnly || c.Path != "/" ||
            !string.Equals(c.Domain, server.IdnHost, StringComparison.OrdinalIgnoreCase) ||
            !Regex.IsMatch(c.Value, @"\A[A-Za-z0-9_-]{43}\z"))
            throw new IOException("Invalid session cookie");
        return c.Value;
    }

    async Task EnsureCurrent(Job j)
    {
        if (!Current(j)) throw new OperationCanceledException();
        var session = await ReadSession(j.Origin, j.Stop.Token);
        if (!Current(j) || session != j.Session) throw new OperationCanceledException();
    }

    void Reply(long id, string status)
    {
        try { core.PostWebMessageAsJson(JsonSerializer.Serialize(new { kind = "kotBackup", id, status })); }
        catch (Exception) { /* renderer may have gone away */ }
    }

    static long Positive(JsonElement value)
    {
        if (value.ValueKind != JsonValueKind.Number || !value.TryGetInt64(out long n) || n < 1 || n > MaxId)
            throw new IOException("Invalid request");
        return n;
    }

    async void Receive(object? sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        long id = 0;
        Job? next = null;
        try
        {
            var server = origin();
            if (closed || !committed || server is null || !Root(e.Source, server) || !Root(core.Source, server)) return;
            string raw = e.WebMessageAsJson;
            if (raw.Length > 256) return;
            using var json = JsonDocument.Parse(raw);
            var obj = json.RootElement;
            if (obj.ValueKind != JsonValueKind.Object) return;
            var fields = obj.EnumerateObject().Select(x => x.Name).ToArray();
            if (fields.Distinct(StringComparer.Ordinal).Count() != fields.Length) return;
            if (obj.TryGetProperty("kind", out var cancel) && cancel.ValueKind == JsonValueKind.String &&
                cancel.GetString() == "cancel")
            {
                if (fields.Length == 2 && obj.TryGetProperty("id", out var target) &&
                    target.ValueKind == JsonValueKind.Number && target.TryGetInt64(out long cancelId) &&
                    job is { } running && running.Id == cancelId && running.Epoch == epoch)
                    running.Stop.Cancel();
                return;
            }
            id = Positive(obj.GetProperty("id"));
            long userId = Positive(obj.GetProperty("userId"));
            if (fields.Length != 3 || obj.GetProperty("kind").GetString() != "export" || job is not null)
            { Reply(id, "failed"); return; }
            next = new Job(id, userId, server, epoch);
            job = next;
            string result;
            try
            {
                next.Session = await ReadSession(server, next.Stop.Token);
                if (!Current(next)) throw new OperationCanceledException();
                if (next.Session is null) throw new Unauthorized();
                result = await Export(next);
            }
            catch (Unauthorized) { result = "unauthorized"; }
            catch (OperationCanceledException) { result = "cancelled"; }
            catch (Exception) { result = "failed"; }
            if (!closed && committed && epoch == next.Epoch && origin() == next.Origin && Root(core.Source, next.Origin))
            {
                // A stale cookie must never revoke a different renderer account.
                if (result != "cancelled")
                {
                    try { await EnsureCurrent(next); }
                    catch (Exception) { result = "cancelled"; }
                }
                if (!closed && committed && epoch == next.Epoch && origin() == next.Origin && Root(core.Source, next.Origin))
                    Reply(id, result);
            }
        }
        catch (Exception) { if (next is null && id > 0 && !closed && committed) Reply(id, "failed"); }
        finally
        {
            if (next is not null && job == next) { job = null; next.Stop.Dispose(); }
        }
    }

    static async Task<HttpResponseMessage> Request(Job j, bool check, CancellationToken cancellation)
    {
        using var request = new HttpRequestMessage(HttpMethod.Post, new Uri(j.Origin, Route + (check ? "/check" : "")));
        request.Content = new StringContent("{\"user_id\":" + j.UserId.ToString(CultureInfo.InvariantCulture) + "}", Encoding.UTF8, "application/json");
        request.Headers.Add("X-KidOnTrack", "1");
        request.Headers.Add("Origin", j.Origin.GetLeftPart(UriPartial.Authority));
        request.Headers.Add("Cookie", Cookie + "=" + j.Session);
        request.Headers.AcceptEncoding.ParseAdd("identity");
        request.Headers.CacheControl = new System.Net.Http.Headers.CacheControlHeaderValue { NoStore = true };
        return await Http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cancellation);
    }

    static string? Header(HttpResponseMessage response, string name)
    {
        if (!response.Content.Headers.TryGetValues(name, out var values)) return null;
        var all = values.ToArray();
        if (all.Length != 1) throw new IOException("Ambiguous backup header");
        return all[0];
    }

    static long Free(string path)
    {
        string root = Path.GetPathRoot(Path.GetFullPath(path)) ?? throw new IOException("Unknown volume");
        return new DriveInfo(root).AvailableFreeSpace;
    }

    async Task Check(Job j)
    {
        await EnsureCurrent(j);
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(j.Stop.Token);
        timeout.CancelAfter(TimeSpan.FromSeconds(8));
        using var response = await Request(j, true, timeout.Token);
        if (response.StatusCode == HttpStatusCode.Unauthorized) throw new Unauthorized();
        if (response.StatusCode != HttpStatusCode.NoContent || response.Headers.Contains("Set-Cookie"))
            throw new IOException("Backup authorization failed");
        using var input = await response.Content.ReadAsStreamAsync(timeout.Token);
        if (await input.ReadAsync(new byte[1], timeout.Token) != 0) throw new IOException("Unexpected authorization body");
        await EnsureCurrent(j);
    }

    async Task<string> Export(Job j)
    {
        var token = j.Stop.Token;
        await EnsureCurrent(j);
        string staging = Path.Combine(profile, "backup-" + Guid.NewGuid().ToString("N") + ".tmp");
        // OS deletes this private staging file on close/process termination.
        using var file = new FileStream(staging, FileMode.CreateNew, FileAccess.ReadWrite, FileShare.None,
            NativeBackupFile.BufferSize, FileOptions.Asynchronous | FileOptions.DeleteOnClose);
        long size;
        using (var response = await Request(j, false, token))
        {
            if (response.StatusCode == HttpStatusCode.Unauthorized) throw new Unauthorized();
            size = NativeBackupFile.Length((int)response.StatusCode, Header(response, "Content-Type"),
                Header(response, "Content-Length"), Header(response, "Content-Encoding"), response.Headers.Contains("Set-Cookie"), Free(profile));
            using var input = await response.Content.ReadAsStreamAsync(token);
            await NativeBackupFile.CopyAsync(input, file, size, token);
            file.Flush(flushToDisk: true);
        }
        await Check(j);
        using var picker = new FolderBrowserDialog { Description = NativeText.Get("client_backup_folder"), UseDescriptionForTitle = true };
        if (picker.ShowDialog(owner) != DialogResult.OK) return "cancelled";
        await Check(j);
        if (Free(picker.SelectedPath) < NativeBackupFile.Reserve || size > Free(picker.SelectedPath) - NativeBackupFile.Reserve)
            throw new IOException("Insufficient destination space");
        string name = "KidOnTrack-" + Guid.NewGuid().ToString("N");
        string partial = Path.Combine(picker.SelectedPath, name + ".partial");
        string target = Path.Combine(picker.SelectedPath, name + ".sqlite3");
        bool owned = false;
        try
        {
            file.Position = 0;
            using (var output = new FileStream(partial, FileMode.CreateNew, FileAccess.Write, FileShare.None,
                NativeBackupFile.BufferSize, FileOptions.Asynchronous))
            {
                owned = true;
                await NativeBackupFile.CopyAsync(file, output, size, token);
                output.Flush(flushToDisk: true);
            }
            // No completed filename before a final live identity check.
            await Check(j);
            token.ThrowIfCancellationRequested();
            File.Move(partial, target, overwrite: false);
            owned = false;
            return "saved";
        }
        finally { if (owned) File.Delete(partial); }
    }
}
