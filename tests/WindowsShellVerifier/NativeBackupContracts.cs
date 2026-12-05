using System.Buffers.Binary;
using System.Text;
using KidOnTrack.Verification;

internal static class NativeBackupContracts
{
    internal static async Task Run()
    {
        int count = 0;
        void Require(bool value) { if (!value) throw new Exception("Backup contract failed"); count++; }
        void Reject(Action action) { try { action(); } catch (IOException) { count++; return; } throw new Exception("Accepted invalid backup"); }
        async Task RejectAsync(Func<Task> action) { try { await action(); } catch (IOException) { count++; return; } throw new Exception("Accepted invalid stream"); }
        long free = 100L * 1024 * 1024;
        Require(NativeBackupFile.Length(200, "application/octet-stream", "69206016", null, false, free) == 69206016);
        foreach (var size in new[] { "", "0", "511", "513", "0512", "-512", "9223372036854775808", "9999999999999999999" })
            Reject(() => NativeBackupFile.Length(200, "application/octet-stream", size, null, false, free));
        foreach (int status in new[] { 204, 206, 302, 401, 503 })
            Reject(() => NativeBackupFile.Length(status, "application/octet-stream", "512", null, false, free));
        Reject(() => NativeBackupFile.Length(200, "text/html", "512", null, false, free));
        Reject(() => NativeBackupFile.Length(200, "application/octet-stream", "512", "gzip", false, free));
        Reject(() => NativeBackupFile.Length(200, "application/octet-stream", "512", null, true, free));
        Reject(() => NativeBackupFile.Length(200, "application/octet-stream", "512", null, false, NativeBackupFile.Reserve + 511));
        byte[] data = new byte[512 * 257];
        Encoding.ASCII.GetBytes("SQLite format 3\0").CopyTo(data, 0);
        BinaryPrimitives.WriteUInt16BigEndian(data.AsSpan(16), 512);
        BinaryPrimitives.WriteUInt32BigEndian(data.AsSpan(28), 257);
        using var output = new MemoryStream();
        await NativeBackupFile.CopyAsync(new MemoryStream(data), output, data.Length, CancellationToken.None);
        Require(output.ToArray().SequenceEqual(data));
        foreach (int size in new[] { 0, 99, data.Length - 1, data.Length + 1 })
        {
            var changed = new byte[size]; Array.Copy(data, changed, Math.Min(size, data.Length));
            await RejectAsync(() => NativeBackupFile.CopyAsync(new MemoryStream(changed), Stream.Null, data.Length, CancellationToken.None));
        }
        var bad = (byte[])data.Clone(); bad[0] = 0;
        await RejectAsync(() => NativeBackupFile.CopyAsync(new MemoryStream(bad), Stream.Null, data.Length, CancellationToken.None));
        bad = (byte[])data.Clone(); bad[16] = 3;
        await RejectAsync(() => NativeBackupFile.CopyAsync(new MemoryStream(bad), Stream.Null, data.Length, CancellationToken.None));
        bad = (byte[])data.Clone(); bad[31] = 2;
        await RejectAsync(() => NativeBackupFile.CopyAsync(new MemoryStream(bad), Stream.Null, data.Length, CancellationToken.None));
        using var stopped = new CancellationTokenSource(); stopped.Cancel();
        try { await NativeBackupFile.CopyAsync(new MemoryStream(data), Stream.Null, data.Length, stopped.Token); throw new Exception("Cancellation ignored"); }
        catch (OperationCanceledException) { count++; }
        Console.WriteLine(count + " Windows backup file contracts PASS");
    }
}
