using System.Buffers.Binary;
using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;

namespace KidOnTrack.Verification;

// Same disk/stream contract as the other native clients. No OS or network dependency.
public static class NativeBackupFile
{
    public const int BufferSize = 64 * 1024;
    public const long Reserve = 16L * 1024 * 1024;
    static readonly byte[] Magic = Encoding.ASCII.GetBytes("SQLite format 3\0");

    public static long Length(int status, string? type, string? declared, string? encoding, bool hasCookie, long available)
    {
        if (status != 200 || !string.Equals(type?.Trim(), "application/octet-stream", StringComparison.OrdinalIgnoreCase) ||
            declared is null || !Regex.IsMatch(declared, @"\A[1-9][0-9]{0,18}\z") ||
            !long.TryParse(declared, NumberStyles.None, CultureInfo.InvariantCulture, out long size) ||
            (encoding is not null && !string.Equals(encoding.Trim(), "identity", StringComparison.OrdinalIgnoreCase)) ||
            hasCookie || size < 512 || size % 512 != 0 || available < Reserve || size > available - Reserve)
            throw new IOException("Invalid backup response or insufficient space");
        return size;
    }

    public static void ValidateHeader(ReadOnlySpan<byte> header, long size)
    {
        if (header.Length != 100 || !header[..16].SequenceEqual(Magic)) throw new IOException("Not SQLite");
        int page = BinaryPrimitives.ReadUInt16BigEndian(header[16..]);
        if (page == 1) page = 65536;
        if (page < 512 || page > 65536 || (page & (page - 1)) != 0 || size < page || size % page != 0)
            throw new IOException("Invalid SQLite page size");
        uint pages = BinaryPrimitives.ReadUInt32BigEndian(header[28..]);
        if (pages != 0 && BinaryPrimitives.ReadUInt32BigEndian(header[24..]) == BinaryPrimitives.ReadUInt32BigEndian(header[92..]) &&
            pages != size / page) throw new IOException("Invalid SQLite page count");
    }

    public static async Task CopyAsync(Stream input, Stream output, long size, CancellationToken cancellation)
    {
        byte[] header = new byte[100];
        await input.ReadExactlyAsync(header, cancellation);
        ValidateHeader(header, size);
        cancellation.ThrowIfCancellationRequested();
        await output.WriteAsync(header, cancellation);
        byte[] buffer = new byte[BufferSize];
        long left = size - header.Length;
        while (left > 0)
        {
            cancellation.ThrowIfCancellationRequested();
            int n = await input.ReadAsync(buffer.AsMemory(0, (int)Math.Min(left, buffer.Length)), cancellation);
            if (n == 0) throw new EndOfStreamException("Incomplete backup");
            cancellation.ThrowIfCancellationRequested();
            await output.WriteAsync(buffer.AsMemory(0, n), cancellation);
            left -= n;
        }
        if (await input.ReadAsync(buffer.AsMemory(0, 1), cancellation) != 0) throw new IOException("Excess backup bytes");
        cancellation.ThrowIfCancellationRequested();
        await output.FlushAsync(cancellation);
    }
}
