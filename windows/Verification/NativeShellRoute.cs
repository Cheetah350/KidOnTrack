using System.Text.RegularExpressions;

namespace KidOnTrack.Verification;

// Same-origin resource policy. Network does not mean certificate trust.
public sealed record NativeShellRoute(NativeShellRoute.Kind Action, string? Asset = null)
{
    public enum Kind { Signed, Network, Deny }
    static NativeShellRoute Denied() => new(Kind.Deny);
    static NativeShellRoute Signed(string asset) => new(Kind.Signed, asset);
    static NativeShellRoute Network() => new(Kind.Network);

    public static NativeShellRoute Decide(Uri origin, string address, string method, bool mainFrame)
    {
        if (address.Length > 65536 || !Uri.TryCreate(address, UriKind.Absolute, out var uri) ||
            uri.Scheme != "https" || uri.UserInfo.Length != 0 ||
            !string.Equals(uri.GetLeftPart(UriPartial.Authority), origin.GetLeftPart(UriPartial.Authority), StringComparison.OrdinalIgnoreCase))
            return Denied();
        // Inspect the raw path before System.Uri normalization.
        var raw = Regex.Match(address, @"\Ahttps://[^/?#\\]+(?<path>/[^?#]*)?(?:\?(?<query>[^#]*))?(?:#.*)?\z",
            RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
        if (!raw.Success) return Denied();
        var path = raw.Groups["path"].Success ? raw.Groups["path"].Value : "/";
        string? query = raw.Groups["query"].Success ? raw.Groups["query"].Value : null;
        if (method == "GET" && path == "/" && query is null) return Signed("/");
        if (method == "GET" && path == "/calendar-oauth") return Signed("/static/calendar-oauth.html");
        if (mainFrame) return Denied();
        if (path.StartsWith("/api/", StringComparison.Ordinal))
        {
            string decoded = Uri.UnescapeDataString(path);
            if (decoded.Contains('\\') || decoded.Contains("//", StringComparison.Ordinal) ||
                Regex.IsMatch(path, "%(?:2f|5c)", RegexOptions.IgnoreCase) ||
                decoded.Split('/').Any(p => p is "." or "..") ||
                !uri.AbsolutePath.StartsWith("/api/", StringComparison.Ordinal)) return Denied();
            return Network();
        }
        if (method != "GET") return Denied();
        string target = path + (query is null ? "" : "?" + query);
        if (target.Length > 1024 || !Regex.IsMatch(target, @"\A/[A-Za-z0-9_./?=&-]*\z") ||
            path != uri.AbsolutePath || path.Contains("//", StringComparison.Ordinal) ||
            path.Split('/').Any(p => p is "." or "..") ||
            (query is not null && (query.Length == 0 || query.Contains('?')))) return Denied();
        if (path == "/manifest.webmanifest" && query is null) return Signed(target);
        // Optional OCR is outside the independently signed core, as on Android.
        if (path.StartsWith("/static/vendor/tesseract/", StringComparison.Ordinal))
            return query is null ? Network() : Denied();
        if (path.StartsWith("/static/", StringComparison.Ordinal) && !path.EndsWith('/')) return Signed(target);
        return Denied();
    }
}
