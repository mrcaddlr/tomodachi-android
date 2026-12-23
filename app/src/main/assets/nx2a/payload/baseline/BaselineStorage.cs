// Lazy, bounded-handle IStorage over the compact baseline extent map.
// It avoids materializing a multi-GB section and avoids opening thousands of
// RomFS files simultaneously (a ConcatenationStorage of LocalStorage objects
// can exhaust Android's file-descriptor limit on large games).
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using LibHac;
using LibHac.Fs;

internal sealed class BaselineStorage : IStorage
{
    private const int MaxOpenFiles = 16;

    private sealed class Map
    {
        public int format { get; set; }
        public long rawSize { get; set; }
        public List<MetadataExtent> metadata { get; set; } = new();
        public List<FileExtent> files { get; set; } = new();
        public NcaInfo nca { get; set; }
    }

    private sealed class NcaInfo
    {
        public int sectionIndex { get; set; }
        public string titleId { get; set; }
    }

    private sealed class MetadataExtent
    {
        public long rawOffset { get; set; }
        public long length { get; set; }
        public long offset { get; set; }
    }

    private sealed class FileExtent
    {
        public long rawOffset { get; set; }
        public long length { get; set; }
        public string source { get; set; }
    }

    private sealed record Part(long Start, long End, string Path, long SourceOffset);
    private readonly record struct OpenFile(FileStream Stream, LinkedListNode<string> Node);

    private readonly long _rawSize;
    private readonly List<Part> _parts;
    private readonly object _gate = new();
    private readonly Dictionary<string, OpenFile> _open = new(StringComparer.Ordinal);
    private readonly LinkedList<string> _lru = new();

    private BaselineStorage(long rawSize, List<Part> parts)
    {
        _rawSize = rawSize;
        _parts = parts;
    }

    public static BaselineStorage Open(string packRoot, ulong expectedTitleId, out long rawSize)
    {
        string baseline = Path.Combine(packRoot, "baseline");
        string mapPath = Path.Combine(baseline, "extents.json");
        string metadataPath = Path.Combine(baseline, "metadata.bin");
        string headerPath = Path.Combine(baseline, "nca_header.bin");
        if (!File.Exists(mapPath) || !File.Exists(metadataPath) || !File.Exists(headerPath) || new FileInfo(headerPath).Length != 0xC00)
            throw new InvalidDataException("data pack has no complete update baseline");

        Map map;
        try
        {
            map = JsonSerializer.Deserialize<Map>(File.ReadAllText(mapPath), new JsonSerializerOptions
            {
                PropertyNameCaseInsensitive = true
            }) ?? throw new InvalidDataException("baseline map is empty");
        }
        catch (JsonException e)
        {
            throw new InvalidDataException("baseline extent map is invalid JSON", e);
        }

        if (map.format != 2 || map.rawSize <= 0 || map.metadata == null || map.files == null || map.nca == null)
            throw new InvalidDataException("unsupported or incomplete baseline map");
        if (map.nca.sectionIndex != 1 || !ulong.TryParse(map.nca.titleId, System.Globalization.NumberStyles.HexNumber,
                System.Globalization.CultureInfo.InvariantCulture, out ulong baselineTitleId) || baselineTitleId != expectedTitleId)
            throw new InvalidDataException("baseline belongs to a different title or Data section");

        string root = Path.GetFullPath(packRoot) + Path.DirectorySeparatorChar;
        long metadataSize = new FileInfo(metadataPath).Length;
        var parts = new List<Part>();
        var metadataSources = new List<(long Start, long End)>();
        foreach (MetadataExtent e in map.metadata)
        {
            ValidateRange(e.rawOffset, e.length, map.rawSize, "metadata raw extent");
            ValidateRange(e.offset, e.length, metadataSize, "metadata source extent");
            if (e.length != 0)
            {
                parts.Add(new Part(e.rawOffset, checked(e.rawOffset + e.length), metadataPath, e.offset));
                metadataSources.Add((e.offset, checked(e.offset + e.length)));
            }
        }
        metadataSources.Sort((a, b) => a.Start.CompareTo(b.Start));
        long metadataCursor = 0;
        foreach (var range in metadataSources)
        {
            if (range.Start != metadataCursor)
                throw new InvalidDataException("baseline metadata source ranges overlap or leave a gap");
            metadataCursor = range.End;
        }
        if (metadataCursor != metadataSize)
            throw new InvalidDataException("baseline metadata file has unreferenced bytes");

        var paths = new HashSet<string>(StringComparer.Ordinal);
        foreach (FileExtent e in map.files)
        {
            ValidateRange(e.rawOffset, e.length, map.rawSize, "file raw extent");
            string rel = SafeRelative(e.source);
            if (!paths.Add(rel)) throw new InvalidDataException($"duplicate baseline source: {rel}");
            string source = Path.GetFullPath(Path.Combine(packRoot, rel.Replace('/', Path.DirectorySeparatorChar)));
            if (!source.StartsWith(root, StringComparison.Ordinal))
                throw new InvalidDataException($"baseline source escapes data pack: {e.source}");
            if (!File.Exists(source) || new FileInfo(source).Length != e.length)
                throw new InvalidDataException($"baseline source is missing or has the wrong size: {e.source}");
            if (e.length != 0) parts.Add(new Part(e.rawOffset, checked(e.rawOffset + e.length), source, 0));
        }

        parts.Sort((a, b) => a.Start.CompareTo(b.Start));
        long cursor = 0;
        foreach (Part part in parts)
        {
            if (part.Start != cursor)
                throw new InvalidDataException(part.Start < cursor
                    ? $"baseline extents overlap at 0x{part.Start:x}"
                    : $"baseline has an unmapped gap at 0x{cursor:x}");
            cursor = part.End;
        }
        if (cursor != map.rawSize)
            throw new InvalidDataException($"baseline ends at 0x{cursor:x}, expected 0x{map.rawSize:x}");

        rawSize = map.rawSize;
        return new BaselineStorage(map.rawSize, parts);
    }

    public override Result Read(long offset, Span<byte> destination)
    {
        Result range = IStorage.CheckAccessRange(offset, destination.Length, _rawSize);
        if (range.IsFailure()) return range;
        if (destination.Length == 0) return Result.Success;

        lock (_gate)
        {
            long position = offset;
            int written = 0;
            while (written < destination.Length)
            {
                int index = FindPart(position);
                if (index < 0) throw new InvalidDataException($"baseline has no extent at 0x{position:x}");
                Part part = _parts[index];
                int count = (int)Math.Min(destination.Length - written, part.End - position);
                FileStream stream = GetStream(part.Path);
                stream.Position = checked(part.SourceOffset + position - part.Start);
                int got = 0;
                while (got < count)
                {
                    int n = stream.Read(destination.Slice(written + got, count - got));
                    if (n == 0) throw new EndOfStreamException($"baseline source ended early: {part.Path}");
                    got += n;
                }
                position += count;
                written += count;
            }
        }
        return Result.Success;
    }

    public override Result Write(long offset, ReadOnlySpan<byte> source)
        => ResultFs.NotImplemented.Log();

    public override Result Flush() => Result.Success;

    public override Result SetSize(long size) => ResultFs.NotImplemented.Log();

    public override Result GetSize(out long size)
    {
        size = _rawSize;
        return Result.Success;
    }

    public override Result OperateRange(Span<byte> outBuffer, OperationId operationId, long offset, long size, ReadOnlySpan<byte> inBuffer)
    {
        if (operationId == OperationId.InvalidateCache) return Result.Success;
        return ResultFs.NotImplemented.Log();
    }

    public override void Dispose()
    {
        lock (_gate)
        {
            foreach (OpenFile file in _open.Values) file.Stream.Dispose();
            _open.Clear();
            _lru.Clear();
        }
        base.Dispose();
    }

    private int FindPart(long position)
    {
        int low = 0, high = _parts.Count - 1;
        while (low <= high)
        {
            int mid = low + ((high - low) >> 1);
            Part p = _parts[mid];
            if (position < p.Start) high = mid - 1;
            else if (position >= p.End) low = mid + 1;
            else return mid;
        }
        return -1;
    }

    private FileStream GetStream(string path)
    {
        if (_open.TryGetValue(path, out OpenFile existing))
        {
            _lru.Remove(existing.Node);
            _lru.AddFirst(existing.Node);
            return existing.Stream;
        }
        if (_open.Count >= MaxOpenFiles)
        {
            string evict = _lru.Last.Value;
            _lru.RemoveLast();
            _open[evict].Stream.Dispose();
            _open.Remove(evict);
        }
        var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 16, FileOptions.RandomAccess);
        var node = _lru.AddFirst(path);
        _open.Add(path, new OpenFile(stream, node));
        return stream;
    }

    private static void ValidateRange(long offset, long length, long limit, string what)
    {
        if (offset < 0 || length < 0 || offset > limit || length > limit - offset)
            throw new InvalidDataException($"invalid {what}");
    }

    private static string SafeRelative(string value)
    {
        if (string.IsNullOrWhiteSpace(value)) throw new InvalidDataException("baseline source path is empty");
        string normalized = value.Replace('\\', '/');
        if (normalized.StartsWith('/') || normalized.Split('/').Any(p => p.Length == 0 || p == "." || p == ".."))
            throw new InvalidDataException($"unsafe baseline source path: {value}");
        return normalized;
    }
}
