using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace KidOnTrack.Verification;

// Candidate only. Caller owns an exclusive, local, ACL-protected directory
// outside the WebView profile and supplies independently authenticated pins.
// This primitive does not handle concurrent hostile filesystem writers,
// distribute trust pins, authorize rollback policy or execute shell bytes.
public sealed class VerifiedShellStore
{
    const int Limit = 8 * 1024 * 1024, MetaLimit = 512 * 1024;
    const string Format = "kidontrack-web-shell-ed25519-v1";
    readonly string root;
    readonly object gate = new();

    public VerifiedShellStore(string privateDirectory)
    {
        if (!Path.IsPathFullyQualified(privateDirectory)) throw Invalid();
        root = Path.GetFullPath(privateDirectory);
        CheckDirectory(root);
    }

    static IOException Invalid() => new("Shell package rejected");
    static string Hash(byte[] bytes) => Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
    static string AssetName(string url) => Hash(Encoding.ASCII.GetBytes(url));

    // Reject junctions, mounted/reparse directories and symlink ancestors,
    // not merely the leaf file. Require a local path on Windows.
    internal static void CheckDirectory(string path)
    {
        if (OperatingSystem.IsWindows() &&
            (!Regex.IsMatch(path, @"\A[A-Za-z]:[\\/]") ||
             new DriveInfo(Path.GetPathRoot(path)!).DriveType != DriveType.Fixed)) throw Invalid();
        for (DirectoryInfo? current = new(path); current != null; current = current.Parent)
        {
            var flags = File.GetAttributes(current.FullName);
            if ((flags & FileAttributes.Directory) == 0 ||
                (flags & (FileAttributes.ReparsePoint | FileAttributes.Device)) != 0) throw Invalid();
        }
    }

    static void CheckFile(string path)
    {
        CheckDirectory(Path.GetDirectoryName(path) ?? throw Invalid());
        var flags = File.GetAttributes(path);
        if ((flags & (FileAttributes.Directory | FileAttributes.ReparsePoint | FileAttributes.Device)) != 0)
            throw Invalid();
    }

    static FileStream Open(string path)
    {
        CheckFile(path);
        return new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read);
    }

    static byte[] Read(string path, int max)
    {
        if (max is < 0 or > Limit) throw Invalid();
        using var input = Open(path);
        if (input.Length > max) throw Invalid();
        using var output = new MemoryStream();
        var buffer = new byte[8192];
        int n;
        while ((n = input.Read(buffer, 0, Math.Min(buffer.Length, max - (int)output.Length + 1))) != 0)
        {
            if (n > max - output.Length) throw Invalid();
            output.Write(buffer, 0, n);
        }
        return output.ToArray();
    }

    static void WriteNew(string path, byte[] bytes)
    {
        CheckDirectory(Path.GetDirectoryName(path) ?? throw Invalid());
        using var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None);
        file.Write(bytes);
        file.Flush(flushToDisk: true);
    }

    static void Entries(string directory, IEnumerable<string> names)
    {
        CheckDirectory(directory);
        var remaining = new HashSet<string>(names, StringComparer.Ordinal);
        foreach (var child in Directory.EnumerateFileSystemEntries(directory))
            if (!remaining.Remove(Path.GetFileName(child))) throw Invalid();
        if (remaining.Count != 0) throw Invalid();
    }

    static bool Hex64(string value) => Regex.IsMatch(value, @"\A[0-9a-f]{64}\z");
    static int Decimal(string value, int digits)
    {
        if (value.Length > digits || !Regex.IsMatch(value, @"\A(?:0|[1-9][0-9]*)\z") ||
            !int.TryParse(value, NumberStyles.None, CultureInfo.InvariantCulture, out int result))
            throw Invalid();
        return result;
    }

    sealed class Package
    {
        readonly string directory;
        public readonly byte[] Metadata;
        public readonly string Bundle, Key, Signature, Worker;
        public readonly ShellVerifier.Asset[] Assets;

        public Package(string candidate)
        {
            directory = Path.GetFullPath(candidate);
            Entries(directory, ["manifest.kot", "worker.js", "assets"]);
            Metadata = Read(Path.Combine(directory, "manifest.kot"), MetaLimit);
            if (Metadata.Any(b => b != 10 && (b < 32 || b > 126))) throw Invalid();
            var lines = Encoding.ASCII.GetString(Metadata).Split('\n');
            if (lines.Length < 8 || lines[0] != "KOT-SHELL-PACKAGE-1" || lines[^1] != "" ||
                !Hex64(lines[1]) || !Hex64(lines[2]) || !Hex64(lines[4]) || lines[3].Length != 88)
                throw Invalid();
            var count = Decimal(lines[5], 3);
            if (count is < 1 or > 256 || lines.Length != count + 7) throw Invalid();
            byte[] sig;
            try { sig = Convert.FromBase64String(lines[3]); }
            catch (FormatException) { throw Invalid(); }
            if (sig.Length != 64 || Convert.ToBase64String(sig) != lines[3]) throw Invalid();
            Bundle = lines[1]; Key = lines[2]; Signature = lines[3]; Worker = lines[4];
            var assets = new List<ShellVerifier.Asset>(count);
            var expected = new HashSet<string>(StringComparer.Ordinal);
            int total = 0;
            for (int i = 6; i < 6 + count; i++)
            {
                var fields = lines[i].Split(' ');
                if (fields.Length != 3 || !Hex64(fields[1]) || fields[2].Length > 1024 ||
                    !Regex.IsMatch(fields[2], @"\A/[A-Za-z0-9_./?=&-]*\z")) throw Invalid();
                var size = Decimal(fields[0], 8);
                if (size > Limit - total || !expected.Add(AssetName(fields[2]))) throw Invalid();
                total += size;
                assets.Add(new ShellVerifier.Asset(fields[2], size, fields[1]));
            }
            // The signature verifier enforces canonical URL grammar, root,
            // ordered identity, and every digest before any use or activation.
            Assets = assets.ToArray();
            Entries(Path.Combine(directory, "assets"), expected);
        }

        string AssetPath(string url) => Path.Combine(directory, "assets", AssetName(url));
        string WorkerPath => Path.Combine(directory, "worker.js");

        public void Verify(byte[] key, string pin, string bundle)
        {
            if (!ShellVerifier.Verify(Assets, Worker, Format, Bundle, Key, Signature, key, pin, bundle,
                url => Open(url == "/sw.js" ? WorkerPath : AssetPath(url)))) throw Invalid();
        }

        public byte[] ReadAsset(string url)
        {
            var asset = Assets.FirstOrDefault(a => a.Url == url) ?? throw Invalid();
            var bytes = Read(AssetPath(url), (int)asset.Bytes);
            if (bytes.LongLength != asset.Bytes || Hash(bytes) != asset.Sha256) throw Invalid();
            return bytes;
        }

        public byte[] ReadWorker()
        {
            var bytes = Read(WorkerPath, Limit);
            if (Hash(bytes) != Worker) throw Invalid();
            return bytes;
        }
    }

    public sealed class LoadedShell
    {
        readonly Func<string, byte[]> asset;
        readonly Func<byte[]> worker;
        public string BundleId { get; }
        internal LoadedShell(string bundle, Func<string, byte[]> asset, Func<byte[]> worker)
        { BundleId = bundle; this.asset = asset; this.worker = worker; }
        // Return verified bytes, never a path that may subsequently change.
        public byte[] ReadAsset(string url) => asset(url);
        public byte[] ReadWorker() => worker();
    }

    string Generation(string name, string expectedBundle)
    {
        CheckDirectory(root);
        if (!Hex64(expectedBundle) || name.Length != 101 ||
            !name.StartsWith(expectedBundle + "-", StringComparison.Ordinal) ||
            !Guid.TryParseExact(name[65..], "D", out var id) || id.ToString("D") != name[65..])
            throw Invalid();
        return Path.Combine(root, name);
    }

    // Stage, re-verify the copied bytes, then rename in the same private
    // directory. Never select automatically, overwrite or delete a generation.
    public string Install(string candidate, byte[] key, string pin, string bundle)
    {
        lock (gate)
        {
            var source = new Package(candidate);
            source.Verify(key, pin, bundle);
            CheckDirectory(root);
            string stage = Path.Combine(root, ".stage-" + Guid.NewGuid().ToString("D"));
            if (Directory.Exists(stage) || File.Exists(stage)) throw Invalid();
            Directory.CreateDirectory(stage);
            try
            {
                Directory.CreateDirectory(Path.Combine(stage, "assets"));
                WriteNew(Path.Combine(stage, "manifest.kot"), source.Metadata);
                foreach (var asset in source.Assets)
                    WriteNew(Path.Combine(stage, "assets", AssetName(asset.Url)), source.ReadAsset(asset.Url));
                WriteNew(Path.Combine(stage, "worker.js"), source.ReadWorker());
                new Package(stage).Verify(key, pin, bundle);
                string name = bundle + "-" + Guid.NewGuid().ToString("D");
                Directory.Move(stage, Generation(name, bundle));
                return name;
            }
            finally
            {
                if (Directory.Exists(stage)) Directory.Delete(stage, recursive: true);
            }
        }
    }

    // Explicit selection with caller-authorized pins, including rollback.
    // Atomic same-volume marker replacement; power-loss durability still
    // requires physical Windows acceptance. No delete-and-recreate fallback.
    public void Select(string name, byte[] key, string pin, string bundle)
    {
        lock (gate)
        {
            new Package(Generation(name, bundle)).Verify(key, pin, bundle);
            string marker = Path.Combine(root, "active");
            string temp = Path.Combine(root, ".active-" + Guid.NewGuid().ToString("D"));
            if (File.Exists(temp) || Directory.Exists(temp)) throw Invalid();
            try
            {
                WriteNew(temp, Encoding.ASCII.GetBytes(name + "\n"));
                if (File.Exists(marker))
                {
                    CheckFile(marker);
                    File.Replace(temp, marker, null);
                }
                else File.Move(temp, marker);
            }
            finally { File.Delete(temp); }
        }
    }

    public LoadedShell Load(byte[] key, string pin, string bundle)
    {
        lock (gate)
        {
            var raw = Read(Path.Combine(root, "active"), 128);
            if (raw.Length != 102 || raw[^1] != 10 || raw.Any(b => b > 127)) throw Invalid();
            var name = Encoding.ASCII.GetString(raw, 0, raw.Length - 1);
            return LoadGeneration(name, key, pin, bundle);
        }
    }

    // Bounded exact-identity recovery; selection and rollback authorization
    // are still explicit caller decisions.
    public string FindVerifiedGeneration(byte[] key, string pin, string bundle)
    {
        lock (gate)
        {
            CheckDirectory(root);
            if (!Hex64(bundle)) throw Invalid();
            var names = new List<string>();
            int seen = 0;
            foreach (string entry in Directory.EnumerateFileSystemEntries(root))
            {
                if (++seen > 64) throw Invalid();
                string name = Path.GetFileName(entry);
                if (!name.StartsWith(bundle + "-", StringComparison.Ordinal)) continue;
                try { Generation(name, bundle); }
                catch (IOException) { continue; }
                names.Add(name);
                if (names.Count > 4) throw Invalid();
            }
            foreach (string name in names.OrderBy(n => n, StringComparer.Ordinal))
            {
                try { LoadGeneration(name, key, pin, bundle); return name; }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
            }
            throw Invalid();
        }
    }

    // Explicit authorized inspection/recovery; does not select or execute.
    public LoadedShell LoadGeneration(string name, byte[] key, string pin, string bundle)
    {
        lock (gate)
        {
            var package = new Package(Generation(name, bundle));
            package.Verify(key, pin, bundle);
            return new LoadedShell(package.Bundle, package.ReadAsset, package.ReadWorker);
        }
    }
}
