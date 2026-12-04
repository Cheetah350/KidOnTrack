using System.Security.Cryptography;
using System.Text.RegularExpressions;

namespace KidOnTrack.Verification;

public sealed class NativeShellProfileException : IOException
{
    public NativeShellProfileException() : base("Existing profile retained; migration required") { }
}

/// Native startup, not a network downloader. Trust pins come from the signed client.
public static class NativeShellBootstrap
{
    const string ProfileMarker = "native-shell-v1";
    static bool Present(string path)
    {
        try { File.GetAttributes(path); return true; }
        catch (FileNotFoundException) { return false; }
        catch (DirectoryNotFoundException) { return false; }
    }

    public static void PrepareProfile(string directory, bool signed)
    {
        VerifiedShellStore.CheckDirectory(directory);
        string marker = Path.Combine(directory, ProfileMarker);
        if (Present(marker))
        {
            var flags = File.GetAttributes(marker);
            if (!signed || (flags & (FileAttributes.Directory | FileAttributes.ReparsePoint | FileAttributes.Device)) != 0 ||
                new FileInfo(marker).Length != 1 || File.ReadAllBytes(marker)[0] != 1)
                throw new NativeShellProfileException();
            return;
        }
        if (!signed) return;
        // An existing profile can contain an active unverified service worker.
        // Do not open it in signed mode, erase it or silently switch origins.
        foreach (string entry in new[] { "WebView", "origin.txt", "origin.txt.tmp", "erase.pending" })
            if (Present(Path.Combine(directory, entry))) throw new NativeShellProfileException();
        using var file = new FileStream(marker, FileMode.CreateNew, FileAccess.Write, FileShare.None);
        file.WriteByte(1);
        file.Flush(flushToDisk: true);
    }

    static bool Hex64(string value) => Regex.IsMatch(value, @"\A[a-f0-9]{64}\z");
    public static VerifiedShellStore.LoadedShell Open(string root, string candidate, byte[] key, string pin, string bundle)
    {
        if (key.Length != 32 || !Hex64(pin) || !Hex64(bundle) ||
            Convert.ToHexString(SHA256.HashData(key)).ToLowerInvariant() != pin)
            throw new IOException("Missing release authorization");
        root = Path.GetFullPath(root);
        VerifiedShellStore.CheckDirectory(Path.GetDirectoryName(root) ?? throw new IOException());
        Directory.CreateDirectory(root);
        VerifiedShellStore.CheckDirectory(root);
        var store = new VerifiedShellStore(root);
        try { return store.Load(key, pin, bundle); }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { }
        string generation;
        try { generation = store.FindVerifiedGeneration(key, pin, bundle); }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            // Recover only the compiled identity from the trusted distribution.
            // Never delete a generation or exceed bounded storage discovery.
            VerifiedShellStore.CheckDirectory(root);
            int entries = 0, matching = 0;
            foreach (string entry in Directory.EnumerateFileSystemEntries(root))
            {
                if (++entries > 60 || (Path.GetFileName(entry).StartsWith(bundle + "-", StringComparison.Ordinal) && ++matching >= 4))
                    throw new IOException("Signed shell recovery bound reached");
            }
            generation = store.Install(candidate, key, pin, bundle);
        }
        store.Select(generation, key, pin, bundle);
        return store.Load(key, pin, bundle);
    }
}
