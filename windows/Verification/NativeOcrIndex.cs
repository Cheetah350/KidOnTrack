using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace KidOnTrack.Verification;

// The index MUST have been read from the independently pinned core.
public static class NativeOcrIndex
{
    public const string Index = "/static/ocr-index.kot";
    public const string Prefix = "/static/vendor/tesseract/";
    static readonly HashSet<string> Required = new(StringComparer.Ordinal) {
        "tesseract.min.js", "worker.min.js", "pdf/pdf.min.mjs", "pdf/pdf.worker.min.mjs",
        "core/tesseract-core.wasm", "core/tesseract-core.wasm.js", "licenses/dependency-lock.json",
        "lang/eng.traineddata.gz", "lang/fra.traineddata.gz", "lang/nld.traineddata.gz", "lang/deu.traineddata.gz",
        "licenses/tesseract.js.txt", "licenses/tesseract.js-core.txt", "licenses/pdfjs-dist.txt",
        "licenses/@tesseract.js-data_eng.txt", "licenses/@tesseract.js-data_fra.txt", "licenses/@tesseract.js-data_nld.txt", "licenses/@tesseract.js-data_deu.txt" };
    sealed record Entry(int Size, string Digest);
    static IOException Invalid() => new("Verified OCR resource unavailable");
    static bool Allowed(string name) => name.Length <= 256 && (Required.Contains(name) ||
        Regex.IsMatch(name, @"\Acore/tesseract-core(?:-[a-z0-9]+){1,4}\.wasm(?:\.js)?\z"));
    static Dictionary<string, Entry> Parse(byte[] raw)
    {
        if (raw.Length > 65536 || raw.Any(b => b != 10 && (b < 32 || b > 126))) throw Invalid();
        var lines = Encoding.ASCII.GetString(raw).Split('\n');
        if (lines.Length < 3 || lines[0] != "KOT-OCR-INDEX-1" ||
            !Regex.IsMatch(lines[1], @"\A(?:0|[1-9][0-9]?)\z") ||
            !int.TryParse(lines[1], out int count) || count > 64 || lines.Length != count + 3 || lines[^1] != "") throw Invalid();
        var entries = new Dictionary<string, Entry>(StringComparer.Ordinal);
        string previous = ""; int total = 0;
        foreach (var line in lines.Skip(2).Take(count))
        {
            var fields = line.Split(' ');
            if (fields.Length != 3 || !Regex.IsMatch(fields[0], @"\A[1-9][0-9]{0,7}\z") ||
                !int.TryParse(fields[0], out int size) || size > 8 * 1024 * 1024 || size > 96 * 1024 * 1024 - total ||
                !Regex.IsMatch(fields[1], @"\A[a-f0-9]{64}\z") || !Allowed(fields[2]) ||
                string.CompareOrdinal(fields[2], previous) <= 0) throw Invalid();
            total += size; previous = fields[2]; entries.Add(previous, new Entry(size, fields[1]));
        }
        if (count != 0 && !Required.IsSubsetOf(entries.Keys)) throw Invalid();
        return entries;
    }

    public static byte[] Read(byte[] verifiedIndex, string target, Func<string, Stream> source)
    {
        if (!target.StartsWith(Prefix, StringComparison.Ordinal)) throw Invalid();
        var name = target[Prefix.Length..];
        if (!Parse(verifiedIndex).TryGetValue(name, out var entry)) throw Invalid();
        byte[] data = new byte[entry.Size];
        using (var stream = source(name))
        {
            stream.ReadExactly(data);
            if (stream.ReadByte() != -1) throw Invalid();
        }
        if (Convert.ToHexString(SHA256.HashData(data)).ToLowerInvariant() != entry.Digest) throw Invalid();
        return data;
    }

    public static Stream OpenPackFile(string root, string name)
    {
        if (!Allowed(name)) throw Invalid();
        string path = root;
        var attrs = File.GetAttributes(path);
        if ((attrs & FileAttributes.ReparsePoint) != 0 || (attrs & FileAttributes.Directory) == 0) throw Invalid();
        var parts = name.Split('/');
        for (int i = 0; i < parts.Length; i++)
        {
            path = Path.Combine(path, parts[i]);
            attrs = File.GetAttributes(path);
            if ((attrs & FileAttributes.ReparsePoint) != 0 || ((attrs & FileAttributes.Directory) != 0) != (i < parts.Length - 1)) throw Invalid();
        }
        return new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read);
    }
}
