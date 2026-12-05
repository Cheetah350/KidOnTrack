using System.Diagnostics;
using System.Reflection;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Runtime.Versioning;
using System.Text;

[SupportedOSPlatform("windows")]
internal static class PrivateBackupContracts
{
    static readonly byte[] Fixture = Encoding.ASCII.GetBytes("synthetic private backup bytes");
    static void Require(bool value, string label)
    {
        if (!value) throw new Exception(label);
    }

    static void Reject(Action action)
    {
        try { action(); }
        catch (IOException) { return; }
        catch (OperationCanceledException) { return; }
        throw new Exception("Unsafe publication accepted");
    }

    internal static void CrashFixture(string root, string phase)
    {
        using var file = PrivateBackupFile.Create(root);
        file.Stream.Write(Fixture);
        file.Flush();
        if (phase == "renamed") file.RenameForPublication(CancellationToken.None);
        else if (phase != "flushed") throw new ArgumentException("Unknown fixture phase");
        Console.WriteLine("ready");
        Console.Out.Flush();
        Thread.Sleep(Timeout.Infinite);
    }

    internal static async Task Run()
    {
        string root = Path.Combine(Path.GetTempPath(), "kot-backup-contract-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        try
        {
            string pending;
            using (var file = PrivateBackupFile.Create(root))
            {
                pending = file.PendingPath;
                file.Stream.Write(Fixture); file.Flush();
                // A failed final authorization simply disposes the handle.
            }
            Require(!File.Exists(pending), "abandoned private staging deleted");

            string target;
            using (var file = PrivateBackupFile.Create(root))
            {
                target = file.TargetPath; pending = file.PendingPath;
                file.Stream.Write(Fixture); file.Flush();
                using var cancelled = new CancellationTokenSource();
                cancelled.Cancel();
                Reject(() => file.Publish(cancelled.Token));
            }
            Require(!File.Exists(target) && !File.Exists(pending), "cancelled publication deleted");

            using (var file = PrivateBackupFile.Create(root))
            {
                target = file.TargetPath; pending = file.PendingPath;
                file.Stream.Write(Fixture); file.Flush();
                File.WriteAllText(target, "existing");
                Reject(() => file.Publish(CancellationToken.None));
            }
            Require(File.ReadAllText(target) == "existing" && !File.Exists(pending), "existing file never overwritten");
            File.Delete(target);

            using (var file = PrivateBackupFile.Create(root))
            {
                target = file.TargetPath; pending = file.PendingPath;
                file.Stream.Write(Fixture); file.Flush();
                Require(file.Publish(CancellationToken.None) == target, "publication path");
            }
            Require(!File.Exists(pending) && File.ReadAllBytes(target).SequenceEqual(Fixture), "published exact bytes");
            var acl = new FileInfo(target).GetAccessControl();
            using var identity = WindowsIdentity.GetCurrent();
            var system = new SecurityIdentifier(WellKnownSidType.LocalSystemSid, null);
            Require(acl.AreAccessRulesProtected && identity.User!.Equals(acl.GetOwner(typeof(SecurityIdentifier))), "published ACL protected");
            Require(acl.GetAccessRules(true, true, typeof(SecurityIdentifier)).Cast<FileSystemAccessRule>().All(r =>
                !r.IsInherited && (r.IdentityReference.Equals(identity.User) || r.IdentityReference.Equals(system))), "no destination ACL inheritance");
            File.Delete(target);

            foreach (string phase in new[] { "flushed", "renamed" })
            {
                string executable = Environment.ProcessPath ?? throw new IOException("No executable");
                var info = new ProcessStartInfo(executable) {
                    UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true, CreateNoWindow = true
                };
                if (string.Equals(Path.GetFileNameWithoutExtension(executable), "dotnet", StringComparison.OrdinalIgnoreCase))
                    info.ArgumentList.Add(Assembly.GetExecutingAssembly().Location);
                info.ArgumentList.Add("--backup-crash-fixture");
                info.ArgumentList.Add(root);
                info.ArgumentList.Add(phase);
                using var process = Process.Start(info) ?? throw new IOException("Fixture start failed");
                try
                {
                    Require(await process.StandardOutput.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(15)) == "ready", "fixture reached crash point");
                    process.Kill();
                    await process.WaitForExitAsync().WaitAsync(TimeSpan.FromSeconds(15));
                    Require(!Directory.EnumerateFiles(root).Any(), "crash leaves no plaintext destination");
                }
                finally
                {
                    if (!process.HasExited) { process.Kill(); await process.WaitForExitAsync(); }
                }
            }
            Console.WriteLine("Windows private ACL, no-overwrite, cancellation and process-termination backup contracts: PASS");
        }
        finally { Directory.Delete(root, recursive: true); }
    }
}
