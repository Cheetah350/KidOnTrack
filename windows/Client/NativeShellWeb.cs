using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using KidOnTrack.Verification;
using Microsoft.Web.WebView2.Core;

internal static class NativeShellWeb
{
    internal sealed record Authorization(byte[] Key, string Pin, string Bundle);
    const string Csp = "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'";

    internal static Authorization? ReadAuthorization()
    {
        var entries = typeof(NativeShellWeb).Assembly.GetCustomAttributes<AssemblyMetadataAttribute>()
            .Where(a => a.Key is "KotShellKey" or "KotShellPin" or "KotShellBundle")
            .ToDictionary(a => a.Key, a => a.Value ?? "", StringComparer.Ordinal);
        string key = entries.GetValueOrDefault("KotShellKey", "");
        string pin = entries.GetValueOrDefault("KotShellPin", "");
        string bundle = entries.GetValueOrDefault("KotShellBundle", "");
        if (key.Length == 0 && pin.Length == 0 && bundle.Length == 0) return null;
        if (new[] { key, pin, bundle }.Any(v => !Regex.IsMatch(v, @"\A[a-f0-9]{64}\z"))) throw new IOException("Invalid release authorization");
        var raw = Convert.FromHexString(key);
        if (Convert.ToHexString(SHA256.HashData(raw)).ToLowerInvariant() != pin) throw new IOException("Release key mismatch");
        return new Authorization(raw, pin, bundle);
    }

    internal static VerifiedShellStore.LoadedShell Load(string profile, Authorization pins) =>
        NativeShellBootstrap.Open(Path.Combine(profile, "VerifiedShell"), Path.Combine(AppContext.BaseDirectory, "kot-shell"),
            pins.Key, pins.Pin, pins.Bundle);

    static string Mime(string asset)
    {
        string path = asset.Split('?')[0];
        if (path == "/" || path.EndsWith(".html", StringComparison.Ordinal)) return "text/html; charset=utf-8";
        if (path == "/manifest.webmanifest") return "application/manifest+json";
        return Path.GetExtension(path) switch
        {
            ".js" or ".mjs" => "text/javascript; charset=utf-8",
            ".css" => "text/css; charset=utf-8",
            ".json" => "application/json",
            ".svg" => "image/svg+xml",
            ".png" => "image/png",
            ".wasm" => "application/wasm",
            ".txt" => "text/plain; charset=utf-8",
            _ => "application/octet-stream"
        };
    }

    static CoreWebView2WebResourceResponse Response(CoreWebView2 core, int status, string type, byte[] bytes)
    {
        string headers = $"Content-Type: {type}\r\nCache-Control: no-store\r\nContent-Security-Policy: {Csp}\r\n" +
            "X-Content-Type-Options: nosniff\r\nX-Frame-Options: DENY\r\nReferrer-Policy: no-referrer\r\n";
        return core.Environment.CreateWebResourceResponse(new MemoryStream(bytes, writable: false), status,
            status == 200 ? "OK" : status == 403 ? "Forbidden" : "Service Unavailable", headers);
    }

    internal static async Task Attach(CoreWebView2 core, Func<Uri?> currentOrigin, VerifiedShellStore.LoadedShell shell)
    {
        await core.AddScriptToExecuteOnDocumentCreatedAsync(
            "if(window===window.top){Object.defineProperty(window,'__kotNativeVerifiedShell',{value:true});Object.defineProperty(window,'__kotWindowsBackup',{value:true});}");
        core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All, CoreWebView2WebResourceRequestSourceKinds.All);
        core.WebResourceRequested += (_, e) =>
        {
            string address = e.Request.Uri;
            bool document = e.ResourceContext == CoreWebView2WebResourceContext.Document;
            if (address == "about:blank" || (!document && (address.StartsWith("data:", StringComparison.OrdinalIgnoreCase) ||
                    address.StartsWith("blob:", StringComparison.OrdinalIgnoreCase)))) return;
            Uri? origin = currentOrigin();
            var route = origin is null ? new NativeShellRoute(NativeShellRoute.Kind.Deny) :
                NativeShellRoute.Decide(origin, address, e.Request.Method, document);
            if (route.Action == NativeShellRoute.Kind.Network)
            {
                if (e.Request.Headers.Contains("X-KidOnTrack") &&
                    e.Request.Headers.GetHeader("X-KidOnTrack") == "1") return; // browser TLS/cookies
                e.Response = Response(core, 403, "text/plain; charset=utf-8", Encoding.UTF8.GetBytes("Unavailable"));
                return;
            }
            if (route.Action == NativeShellRoute.Kind.Deny)
            {
                e.Response = Response(core, 403, "text/plain; charset=utf-8", Encoding.UTF8.GetBytes("Unavailable"));
                return;
            }
            try {
                string asset = route.Asset!;
                byte[] data = asset.StartsWith(NativeOcrIndex.Prefix, StringComparison.Ordinal)
                    ? NativeOcrIndex.Read(shell.ReadAsset(NativeOcrIndex.Index), asset,
                        name => NativeOcrIndex.OpenPackFile(Path.Combine(AppContext.BaseDirectory, "kot-ocr"), name))
                    : shell.ReadAsset(asset);
                e.Response = Response(core, 200, Mime(asset), data);
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
            {
                e.Response = Response(core, 503, "text/plain; charset=utf-8", Encoding.UTF8.GetBytes("Verified resource unavailable"));
            }
        };
    }

    internal static string Notice(bool profile) => System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName switch
    {
        "fr" => profile ? "Profil existant conservé. Migration du profil requise." : "Interface signée indisponible. Fermez puis rouvrez sans effacer les données.",
        "nl" => profile ? "Bestaand profiel behouden. Profielmigratie vereist." : "Ondertekende interface niet beschikbaar. Sluit en heropen zonder gegevens te wissen.",
        "de" => profile ? "Vorhandenes Profil bleibt erhalten. Profilmigration erforderlich." : "Signierte Oberfläche nicht verfügbar. Schließen und erneut öffnen, ohne Daten zu löschen.",
        _ => profile ? "Existing profile retained. Profile migration required." : "Signed interface unavailable. Close and reopen without clearing data."
    };
}
