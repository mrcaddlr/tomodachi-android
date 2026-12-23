// Capture a base Program NCA's decrypted raw Data section as compact metadata gaps
// plus RomFS file extents. The data pack later reuses unchanged files from merged RomFS.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using LibHac.Fs;
using LibHac.FsSystem;
using LibHac.Tools.FsSystem.NcaUtils;
using LibHac.Tools.FsSystem.RomFs;

internal static class BaselineCapture
{
    private sealed class FileExtent
    {
        public long rawOffset { get; set; }
        public long length { get; set; }
        public string path { get; set; }
    }

    private sealed class MetadataExtent
    {
        public long rawOffset { get; set; }
        public long length { get; set; }
        public long offset { get; set; }
    }

    private sealed class NcaInfo
    {
        public long sectionOffset { get; set; }
        public int sectionIndex { get; set; }
        public string titleId { get; set; }
    }

    private sealed class ExtentMap
    {
        public int format { get; set; } = 2;
        public long rawSize { get; set; }
        public NcaInfo nca { get; set; }
        public List<MetadataExtent> metadata { get; set; } = new();
        public List<FileExtent> files { get; set; } = new();
    }

    public static void Write(Nca baseProgram, string outputDirectory)
    {
        const int sectionIndex = 1; // Program NCA Data section
        if (!baseProgram.SectionExists(sectionIndex))
            throw new InvalidDataException("base Program NCA has no Data section to preserve");

        NcaFsHeader fsHeader = baseProgram.GetFsHeader(sectionIndex);
        if (fsHeader.FormatType != NcaFormatType.Romfs || fsHeader.HashType != NcaHashType.Ivfc)
            throw new NotSupportedException("baseline capture currently requires an IVFC RomFS Data section");
        if (fsHeader.EncryptionType == NcaEncryptionType.AesCtrEx)
            throw new NotSupportedException("a base Data section using AES-CTR-EX cannot be captured as a base-game baseline");
        if (fsHeader.ExistsSparseLayer())
            throw new NotSupportedException("sparse base RomFS sections are not supported by baseline format v2");
        if (fsHeader.ExistsCompressionLayer())
            throw new NotSupportedException("compressed base RomFS sections are not supported by baseline format v2");

        using IStorage raw = baseProgram.OpenRawStorage(sectionIndex);
        using IStorage logical = baseProgram.OpenStorage(sectionIndex, IntegrityCheckLevel.ErrorOnInvalid);
        using var romfs = new RomFsFileSystem(logical);
        byte[] header = new byte[0xC00];
        baseProgram.BaseStorage.Read(0, header).ThrowIfFailure();
        WriteFromStorage(raw, fsHeader, romfs, baseProgram.Header.GetSectionStartOffset(sectionIndex), sectionIndex,
            baseProgram.Header.TitleId, header, outputDirectory);
    }

    // Also used after applying an update: raw is then the BKTR-merged logical
    // section, and fsHeader is the update NCA's header describing that merged view.
    public static void WriteFromStorage(IStorage raw, NcaFsHeader fsHeader, RomFsFileSystem romfs,
        long sectionOffset, int sectionIndex, ulong titleId, byte[] ncaHeader, string outputDirectory)
    {
        if (fsHeader.FormatType != NcaFormatType.Romfs || fsHeader.HashType != NcaHashType.Ivfc)
            throw new NotSupportedException("baseline capture requires an IVFC RomFS section");
        if (fsHeader.ExistsSparseLayer() || fsHeader.ExistsCompressionLayer())
            throw new NotSupportedException("sparse or compressed RomFS sections are not supported by baseline format v2");
        if (ncaHeader == null || ncaHeader.Length != 0xC00)
            throw new InvalidDataException("baseline capture requires the original 0xC00-byte NCA header");

        NcaFsIntegrityInfoIvfc ivfc = fsHeader.GetIntegrityInfoIvfc();
        if (ivfc.LevelCount < 2 || ivfc.LevelCount > 7)
            throw new InvalidDataException($"invalid base IVFC level count: {ivfc.LevelCount}");
        long lastIvfcLevelOffset = ivfc.GetLevelOffset(ivfc.LevelCount - 1);
        raw.GetSize(out long rawSize).ThrowIfFailure();

        var map = new ExtentMap
        {
            rawSize = rawSize,
            nca = new NcaInfo { sectionOffset = sectionOffset, sectionIndex = sectionIndex, titleId = titleId.ToString("x16") }
        };
        EnumerateDirectory(romfs, "/", map.files, lastIvfcLevelOffset);
        map.files.Sort((a, b) => a.rawOffset.CompareTo(b.rawOffset));
        ValidateFileExtents(map.files, rawSize);

        string parent = Path.GetFullPath(outputDirectory);
        string temp = parent + ".partial";
        if (Directory.Exists(temp)) Directory.Delete(temp, recursive: true);
        Directory.CreateDirectory(temp);
        try
        {
            File.WriteAllBytes(Path.Combine(temp, "nca_header.bin"), ncaHeader);
            string metadataPath = Path.Combine(temp, "metadata.bin");
            using (var metadata = new FileStream(metadataPath, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                byte[] buffer = new byte[1 << 20];
                long rawCursor = 0;
                long metadataCursor = 0;
                foreach (FileExtent file in map.files.Where(f => f.length > 0))
                {
                    if (file.rawOffset > rawCursor)
                    {
                        long length = file.rawOffset - rawCursor;
                        CopyRawRange(raw, rawCursor, length, buffer, metadata);
                        map.metadata.Add(new MetadataExtent { rawOffset = rawCursor, length = length, offset = metadataCursor });
                        metadataCursor += length;
                    }
                    rawCursor = checked(file.rawOffset + file.length);
                }
                if (rawCursor < rawSize)
                {
                    long length = rawSize - rawCursor;
                    CopyRawRange(raw, rawCursor, length, buffer, metadata);
                    map.metadata.Add(new MetadataExtent { rawOffset = rawCursor, length = length, offset = metadataCursor });
                }
            }

            File.WriteAllText(Path.Combine(temp, "extents.json"), JsonSerializer.Serialize(map,
                new JsonSerializerOptions { PropertyNamingPolicy = JsonNamingPolicy.CamelCase, WriteIndented = true }) + "\n");
            string backup = parent + ".previous";
            if (Directory.Exists(backup)) Directory.Delete(backup, recursive: true);
            bool movedOld = false;
            if (Directory.Exists(parent))
            {
                Directory.Move(parent, backup);
                movedOld = true;
            }
            try
            {
                Directory.Move(temp, parent);
                if (movedOld) Directory.Delete(backup, recursive: true);
            }
            catch
            {
                if (Directory.Exists(parent)) Directory.Delete(parent, recursive: true);
                if (movedOld && Directory.Exists(backup)) Directory.Move(backup, parent);
                throw;
            }
        }
        catch
        {
            if (Directory.Exists(temp)) Directory.Delete(temp, recursive: true);
            throw;
        }
    }

    private static void EnumerateDirectory(RomFsFileSystem romfs, string directory,
        List<FileExtent> files, long lastIvfcLevelOffset)
    {
        if (!romfs.FileTable.TryOpenDirectory(directory, out var position))
            throw new InvalidDataException($"RomFS directory disappeared during baseline capture: {directory}");

        while (romfs.FileTable.FindNextFile(ref position, out RomFileInfo info, out string name))
        {
            string path = directory == "/" ? name : directory.TrimEnd('/') + "/" + name;
            if (path.StartsWith('/') || path.Contains("../", StringComparison.Ordinal) || path == "..")
                throw new InvalidDataException($"unsafe RomFS path during baseline capture: {path}");
            long rawOffset = checked(lastIvfcLevelOffset + romfs.Header.DataOffset + info.Offset);
            files.Add(new FileExtent { rawOffset = rawOffset, length = info.Length, path = path });
        }

        while (romfs.FileTable.FindNextDirectory(ref position, out string childName))
        {
            string child = directory == "/" ? "/" + childName : directory.TrimEnd('/') + "/" + childName;
            EnumerateDirectory(romfs, child, files, lastIvfcLevelOffset);
        }
    }

    private static void ValidateFileExtents(List<FileExtent> files, long rawSize)
    {
        long cursor = -1;
        var names = new HashSet<string>(StringComparer.Ordinal);
        foreach (FileExtent file in files)
        {
            if (!names.Add(file.path)) throw new InvalidDataException($"duplicate RomFS path: {file.path}");
            if (file.rawOffset < 0 || file.length < 0 || file.rawOffset > rawSize || file.length > rawSize - file.rawOffset)
                throw new InvalidDataException($"RomFS file extent is outside the raw section: {file.path}");
            if (file.length == 0) continue;
            if (file.rawOffset < cursor) throw new InvalidDataException($"overlapping RomFS file extent: {file.path}");
            cursor = checked(file.rawOffset + file.length);
        }
    }

    private static void CopyRawRange(IStorage raw, long offset, long length, byte[] buffer, Stream destination)
    {
        while (length > 0)
        {
            int count = (int)Math.Min(buffer.Length, length);
            raw.Read(offset, buffer.AsSpan(0, count)).ThrowIfFailure();
            destination.Write(buffer, 0, count);
            offset += count;
            length -= count;
        }
    }
}
