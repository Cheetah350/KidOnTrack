using System.Text.RegularExpressions;

namespace KidOnTrack.Verification;

public static class NativeOAuthRoute
{
    public static bool Allows(Uri origin, string address)
    {
        if (address.Length > 8192 || !Uri.TryCreate(address, UriKind.Absolute, out var uri) || uri.Scheme != "https" ||
            uri.UserInfo.Length != 0 || !uri.IsDefaultPort || uri.Fragment.Length != 0 || uri.Query.Length == 0) return false;
        // Match raw endpoints to avoid Uri normalization and explicit ports.
        var google = address.StartsWith("https://accounts.google.com/o/oauth2/v2/auth?", StringComparison.Ordinal);
        var outlook = address.StartsWith("https://login.microsoftonline.com/common/oauth2/v2.0/authorize?", StringComparison.Ordinal);
        if (!google && !outlook) return false;
        var fields = new Dictionary<string, string>(StringComparer.Ordinal);
        try
        {
            foreach (var part in uri.Query[1..].Split('&'))
            {
                var sep = part.IndexOf('=');
                if (sep <= 0) return false;
                var value = Uri.UnescapeDataString(part[(sep + 1)..].Replace('+', ' '));
                if (value.Length == 0 || value.Length > 4096 || value.Any(c => c < 32 || c > 126) || !fields.TryAdd(part[..sep], value)) return false;
            }
        }
        catch (UriFormatException) { return false; }
        string[] expected = ["client_id", "response_type", "redirect_uri", "scope", "state", "code_challenge", "code_challenge_method", "prompt", google ? "access_type" : "response_mode"];
        return fields.Count == expected.Length && expected.All(fields.ContainsKey) && fields["response_type"] == "code" &&
            fields["redirect_uri"] == origin.GetLeftPart(UriPartial.Authority) + "/calendar-oauth" && fields["code_challenge_method"] == "S256" &&
            Regex.IsMatch(fields["state"], @"\An_[A-Za-z0-9_-]{43}\z") && Regex.IsMatch(fields["code_challenge"], @"\A[A-Za-z0-9_-]{43}\z") &&
            (google ? fields["access_type"] == "offline" && fields["prompt"] == "consent" : fields["response_mode"] == "query" && fields["prompt"] == "select_account");
    }
}
