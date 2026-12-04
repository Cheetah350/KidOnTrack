using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using Org.BouncyCastle.Crypto.Parameters;
using Org.BouncyCastle.Crypto.Signers;

namespace KidOnTrack.Verification;

// Independent verifier used by the signed native client and console contracts.
public static class ShellVerifier
{
    const long Limit = 8L * 1024 * 1024;
    const string Format = "kidontrack-web-shell-ed25519-v1";
    public sealed record Asset(string Url, long Bytes, string Sha256);

    static bool IsHex(string? value) => value is not null && Regex.IsMatch(value, @"\A[0-9a-f]{64}\z");
    static string Hex(byte[] value) => Convert.ToHexString(value).ToLowerInvariant();
    static string Hash(byte[] value) => Hex(SHA256.HashData(value));

    static bool SafeUrl(string? url)
    {
        if (url is null || url.Length > 1024 || !Regex.IsMatch(url, @"\A/[A-Za-z0-9_./?=&-]*\z")) return false;
        string[] parts = url.Split('?');
        if (parts.Length > 2 || (parts.Length == 2 && parts[1].Length == 0)) return false;
        var path = parts[0];
        if (path == "/" || path == "/manifest.webmanifest") return parts.Length == 1;
        return path.StartsWith("/static/", StringComparison.Ordinal) &&
            path[8..].Split('/').All(p => p.Length != 0 && p != "." && p != "..");
    }

    // Same physical mapping as the Python signing manifest.
    static string PhysicalPath(string url)
    {
        int query = url.IndexOf('?');
        var path = query < 0 ? url : url[..query];
        return path switch { "/" => "index.html", "/manifest.webmanifest" => "manifest.webmanifest", _ => path[8..] };
    }

    static string? Identity(Asset[] assets, string workerHash)
    {
        if (assets.Length is < 1 or > 256 || !IsHex(workerHash)) return null;
        var seen = new HashSet<string>(StringComparer.Ordinal);
        var files = new HashSet<string>(StringComparer.Ordinal);
        long total = 0;
        var json = new StringBuilder("{\"assets\":[");
        foreach (var a in assets)
        {
            if (a is null || !SafeUrl(a.Url) || !IsHex(a.Sha256) ||
                a.Bytes < 0 || a.Bytes > Limit - total || !seen.Add(a.Url) || !files.Add(PhysicalPath(a.Url))) return null;
            total += a.Bytes;
            if (seen.Count > 1) json.Append(',');
            json.Append("{\"bytes\":").Append(a.Bytes.ToString(CultureInfo.InvariantCulture))
                .Append(",\"sha256\":\"").Append(a.Sha256).Append("\",\"url\":\"").Append(a.Url).Append("\"}");
        }
        if (!seen.Contains("/")) return null;
        json.Append("],\"protocol\":1,\"worker_sha256\":\"").Append(workerHash).Append("\"}");
        return Hash(Encoding.ASCII.GetBytes(json.ToString()));
    }

    static bool Matches(Stream? stream, long max, long? exact, string expected)
    {
        if (stream is null) return false;
        using (stream)
        using (var digest = IncrementalHash.CreateHash(HashAlgorithmName.SHA256))
        {
            byte[] buffer = new byte[8192];
            long total = 0;
            int n;
            while ((n = stream.Read(buffer, 0, buffer.Length)) != 0)
            {
                if (n < 0 || n > max-total) return false;
                total += n; digest.AppendData(buffer, 0, n);
            }
            return (!exact.HasValue || exact.Value == total) && Hex(digest.GetHashAndReset()) == expected;
        }
    }

    // Only the independently trusted caller may supply the pins and staged immutable source.
    public static bool Verify(IReadOnlyList<Asset> inventory, string workerHash, string signatureFormat,
        string declaredBundle, string declaredKey, string signature, byte[] rawKey,
        string expectedKey, string expectedBundle, Func<string, Stream> source)
    {
        try
        {
            if (inventory is null || inventory.Count is < 1 or > 256 || rawKey is null || rawKey.Length != 32 ||
                signatureFormat != Format || !IsHex(expectedKey) || !IsHex(expectedBundle) ||
                declaredBundle != expectedBundle || declaredKey != expectedKey || source is null ||
                signature is null || signature.Length != 88) return false;
            var key = (byte[])rawKey.Clone();
            var assets = inventory.ToArray();
            if (Hash(key) != expectedKey || Identity(assets, workerHash) != expectedBundle) return false;
            var sig = Convert.FromBase64String(signature);
            if (sig.Length != 64 || Convert.ToBase64String(sig) != signature) return false;
            var payload = Encoding.ASCII.GetBytes("KidOnTrack web shell signature v1\0")
                .Concat(Convert.FromHexString(expectedBundle)).ToArray();
            var verifier = new Ed25519Signer();
            verifier.Init(false, new Ed25519PublicKeyParameters(key, 0));
            verifier.BlockUpdate(payload, 0, payload.Length);
            if (!verifier.VerifySignature(sig)) return false;
            foreach (var a in assets)
                if (!Matches(source(a.Url), a.Bytes, a.Bytes, a.Sha256)) return false;
            return Matches(source("/sw.js"), Limit, null, workerHash);
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or ArgumentException or FormatException or CryptographicException or InvalidOperationException)
        { return false; }
    }
}
