using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;
using Microsoft.Win32.SafeHandles;
using KidOnTrack.Verification;

// Windows 10/11 NTFS only. Explicit protected ACL at creation, not after
// writing. Keep delete-on-close active until a handle-relative, no-replace
// rename has succeeded under the last live server authorization.
// See Microsoft FILE_RENAME_INFO and FILE_DISPOSITION_INFORMATION_EX.
internal sealed class PrivateBackupFile : IDisposable
{
    const int FileRenameInfo = 3, FileAttributeTagInfo = 9, FileDispositionInfoEx = 21;
    const uint FileDispositionOnClose = 8;
    readonly SafeFileHandle directory;
    readonly FileStream stream;
    readonly string targetName;
    bool renamed, disposed;

    internal string PendingPath { get; }
    internal string TargetPath { get; }
    internal Stream Stream => stream;

    PrivateBackupFile(SafeFileHandle directory, FileStream stream, string pending, string target)
    {
        this.directory = directory; this.stream = stream;
        PendingPath = pending; TargetPath = target; targetName = Path.GetFileName(target);
    }

    [StructLayout(LayoutKind.Sequential)]
    struct AttributeTag
    {
        internal uint Attributes, ReparseTag;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    static extern SafeFileHandle CreateFileW(string path, uint access, uint share, IntPtr security,
        uint disposition, uint flags, IntPtr template);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    static extern bool GetFileInformationByHandleEx(SafeFileHandle file, int kind, out AttributeTag value, uint size);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    static extern bool SetFileInformationByHandle(SafeFileHandle file, int kind, byte[] value, uint size);

    static IOException NativeFailure(string operation) =>
        new(operation, new Win32Exception(Marshal.GetLastWin32Error()));

    internal static PrivateBackupFile Create(string selected)
    {
        if (!OperatingSystem.IsWindows()) throw new PlatformNotSupportedException();
        string folder = Path.GetFullPath(selected);
        string root = Path.GetPathRoot(folder) ?? throw new IOException("Unknown backup volume");
        if (root.Length != 3 || !char.IsAsciiLetter(root[0]) || root[1] != ':' || root[2] != '\\')
            throw new IOException("Backup destination requires a local NTFS volume");
        var drive = new DriveInfo(root);
        if (drive.DriveType is not (DriveType.Fixed or DriveType.Removable) ||
            !string.Equals(drive.DriveFormat, "NTFS", StringComparison.OrdinalIgnoreCase))
            throw new IOException("Backup destination requires a local NTFS volume");
        for (DirectoryInfo? parent = new DirectoryInfo(folder); parent is not null; parent = parent.Parent)
            if ((parent.Attributes & (FileAttributes.Directory | FileAttributes.ReparsePoint)) != FileAttributes.Directory)
                throw new IOException("Redirected backup destination");

        // FILE_ADD_FILE | FILE_TRAVERSE | FILE_READ_ATTRIBUTES; share read/write
        // but not delete, so the selected directory itself cannot be replaced.
        var directory = CreateFileW(folder, 0xA2, 3, IntPtr.Zero, 3, 0x02200000, IntPtr.Zero);
        if (directory.IsInvalid)
        {
            var error = NativeFailure("Open backup destination");
            directory.Dispose(); throw error;
        }
        try
        {
            if (!GetFileInformationByHandleEx(directory, FileAttributeTagInfo, out var attributes, 8))
                throw NativeFailure("Inspect backup destination");
            if ((attributes.Attributes & 0x410) != 0x10) throw new IOException("Redirected backup destination");

            using var identity = WindowsIdentity.GetCurrent();
            SecurityIdentifier user = identity.User ?? throw new IOException("No Windows user identity");
            var system = new SecurityIdentifier(WellKnownSidType.LocalSystemSid, null);
            var acl = new FileSecurity();
            acl.SetOwner(user);
            acl.SetAccessRuleProtection(isProtected: true, preserveInheritance: false);
            acl.AddAccessRule(new FileSystemAccessRule(user, FileSystemRights.FullControl, AccessControlType.Allow));
            if (!system.Equals(user))
                acl.AddAccessRule(new FileSystemAccessRule(system, FileSystemRights.FullControl, AccessControlType.Allow));

            string name = "KidOnTrack-" + Guid.NewGuid().ToString("N");
            string partial = Path.Combine(folder, name + ".partial");
            string target = Path.Combine(folder, name + ".sqlite3");
            // CreateFile receives the security descriptor atomically through
            // the .NET ACL overload. Never open an existing file or inherit
            // the selected folder's ACL.
            var stream = FileSystemAclExtensions.Create(new FileInfo(partial), FileMode.CreateNew,
                FileSystemRights.FullControl, FileShare.None, NativeBackupFile.BufferSize,
                FileOptions.Asynchronous | FileOptions.DeleteOnClose, acl);
            try
            {
                var actual = stream.GetAccessControl();
                if (!actual.AreAccessRulesProtected || !user.Equals(actual.GetOwner(typeof(SecurityIdentifier))))
                    throw new IOException("Private backup ACL not applied");
                var rules = actual.GetAccessRules(true, true, typeof(SecurityIdentifier)).Cast<FileSystemAccessRule>().ToArray();
                if (rules.Length == 0 || !rules.Any(r => r.IdentityReference.Equals(user) &&
                        r.AccessControlType == AccessControlType.Allow && (r.FileSystemRights & FileSystemRights.FullControl) == FileSystemRights.FullControl) ||
                    rules.Any(r => r.IsInherited || r.AccessControlType != AccessControlType.Allow ||
                        (!r.IdentityReference.Equals(user) && !r.IdentityReference.Equals(system))))
                    throw new IOException("Unexpected backup ACL");
                return new PrivateBackupFile(directory, stream, partial, target);
            }
            catch { stream.Dispose(); throw; }
        }
        catch { directory.Dispose(); throw; }
    }

    internal void Flush() => stream.Flush(flushToDisk: true);

    // Kept as a separate step for the crash-after-rename contract. Delete-on-
    // close remains armed here: even a renamed file is not committed yet.
    internal void RenameForPublication(CancellationToken cancellation)
    {
        if (disposed || renamed) throw new InvalidOperationException();
        cancellation.ThrowIfCancellationRequested();
        byte[] name = Encoding.Unicode.GetBytes(targetName + "\0");
        int rootOffset = IntPtr.Size == 8 ? 8 : 4;
        int lengthOffset = rootOffset + IntPtr.Size, nameOffset = lengthOffset + 4;
        byte[] buffer = new byte[Math.Max(nameOffset + name.Length, IntPtr.Size == 8 ? 24 : 16)];
        // Flags/ReplaceIfExists remains zero. RootDirectory pins the
        // destination. FileNameLength excludes the optional terminator.
        byte[] handle = IntPtr.Size == 8 ? BitConverter.GetBytes(directory.DangerousGetHandle().ToInt64()) :
                                          BitConverter.GetBytes(directory.DangerousGetHandle().ToInt32());
        handle.CopyTo(buffer, rootOffset);
        BitConverter.GetBytes((uint)(name.Length - 2)).CopyTo(buffer, lengthOffset);
        name.CopyTo(buffer, nameOffset);
        if (!SetFileInformationByHandle(stream.SafeFileHandle, FileRenameInfo, buffer, (uint)buffer.Length))
            throw NativeFailure("Publish backup name");
        GC.KeepAlive(directory);
        renamed = true;
    }

    internal string Publish(CancellationToken cancellation)
    {
        RenameForPublication(cancellation);
        cancellation.ThrowIfCancellationRequested();
        // Clear only the on-close disposition, on the same exclusive handle.
        // If the filesystem refuses this operation, fail closed; never fall
        // back to a named, unprotected plaintext copy.
        byte[] keep = BitConverter.GetBytes(FileDispositionOnClose);
        if (!SetFileInformationByHandle(stream.SafeFileHandle, FileDispositionInfoEx, keep, (uint)keep.Length))
            throw NativeFailure("Commit backup file");
        stream.Dispose();
        if (!File.Exists(TargetPath)) throw new IOException("Backup file was not retained");
        return TargetPath;
    }

    public void Dispose()
    {
        if (disposed) return;
        disposed = true;
        try { stream.Dispose(); }
        finally { directory.Dispose(); }
    }
}
