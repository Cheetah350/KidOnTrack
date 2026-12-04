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

    public enum ProfileState { Legacy, Signed, MigrationRequired }
    public static ProfileState InspectProfile(string directory, bool signed)
    {
        VerifiedShellStore.CheckDirectory(directory);
        string marker = Path.Combine(directory, ProfileMarker);
        if (Present(marker))
        {
            var flags = File.GetAttributes(marker);
            if (!signed || (flags & (FileAttributes.Directory | FileAttributes.ReparsePoint | FileAttributes.Device)) != 0 ||
                new FileInfo(marker).Length != 1 || File.ReadAllBytes(marker)[0] != 1)
                throw new NativeShellProfileException();
            return ProfileState.Signed;
        }
        if (!signed) return ProfileState.Legacy;
        // An interrupted explicit data wipe must be resumed by its original
        // client; never reinterpret it as permission to migrate or erase.
        if (Present(Path.Combine(directory, "erase.pending"))) throw new NativeShellProfileException();
        foreach (string entry in new[] { "WebView", "origin.txt", "origin.txt.tmp" })
        {
            var path = Path.Combine(directory, entry);
            if (!Present(path)) continue;
            var flags = File.GetAttributes(path);
            if ((flags & (FileAttributes.ReparsePoint | FileAttributes.Device)) != 0 ||
                ((flags & FileAttributes.Directory) != 0) != (entry == "WebView"))
                throw new NativeShellProfileException();
        }
        // A new profile also follows the same cache-only transition. The
        // marker is written only after verified shell loading and WebView2's
        // selective service-worker/cache cleanup have actually succeeded.
        return ProfileState.MigrationRequired;
    }

    public static void CompleteProfileMigration(string directory)
    {
        if (InspectProfile(directory, true) != ProfileState.MigrationRequired) throw new NativeShellProfileException();
        string marker = Path.Combine(directory, ProfileMarker);
        string temporary = marker + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            using (var file = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                file.WriteByte(1);
                file.Flush(flushToDisk: true);
            }
            File.Move(temporary, marker, overwrite: false);
        }
        finally { if (File.Exists(temporary)) File.Delete(temporary); }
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
