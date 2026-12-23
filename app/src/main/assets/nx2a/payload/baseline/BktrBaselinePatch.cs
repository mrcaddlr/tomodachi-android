// Reimplementation of Nca.OpenRawStorageWithPatch for an externally reconstructed
// decrypted base section. It mirrors LibHac's own relocation-tree construction, but
// injects the baseline IStorage instead of asking a base Nca to decrypt an NCA again.
using System;
using System.IO;
using System.Runtime.InteropServices;
using LibHac.Common;
using LibHac.Fs;
using LibHac.FsSystem;
using LibHac.Tools.FsSystem.NcaUtils;

internal static class BktrBaselinePatch
{
    public static IStorage OpenRawStorageWithBaseline(Nca patchNca, int index, IStorage baseRaw)
    {
        IStorage patchRaw = patchNca.OpenRawStorage(index);
        patchRaw.GetSize(out long patchSize).ThrowIfFailure();
        baseRaw.GetSize(out long baseSize).ThrowIfFailure();
        NcaFsPatchInfo patchInfo = patchNca.GetFsHeader(index).GetPatchInfo();
        if (patchInfo.RelocationTreeSize == 0)
            return patchRaw;
        if (patchInfo.RelocationTreeOffset < 0 || patchInfo.RelocationTreeSize < 0 ||
            patchInfo.RelocationTreeOffset > patchSize || patchInfo.RelocationTreeSize > patchSize - patchInfo.RelocationTreeOffset)
            throw new InvalidDataException("update relocation tree is outside its raw section");

        BucketTree.Header header = default;
        patchInfo.RelocationTreeHeader.CopyTo(MemoryMarshal.AsBytes(MemoryMarshal.CreateSpan(ref header, 1)));
        if (header.EntryCount <= 0) throw new InvalidDataException("update relocation tree has no entries");
        long nodeSize = IndirectStorage.QueryNodeStorageSize(header.EntryCount);
        long entrySize = IndirectStorage.QueryEntryStorageSize(header.EntryCount);
        var treeStorage = new CachedStorage(
            new SubStorage(patchRaw, patchInfo.RelocationTreeOffset, patchInfo.RelocationTreeSize),
            IndirectStorage.NodeSize, 4, leaveOpen: true);
        var nodes = new ValueSubStorage(treeStorage, 0, nodeSize);
        try
        {
            var entries = new ValueSubStorage(treeStorage, nodeSize, entrySize);
            try
            {
                var indirect = new IndirectStorage();
                indirect.Initialize(new ArrayPoolMemoryResource(), ref nodes, ref entries, header.EntryCount).ThrowIfFailure();
                indirect.SetStorage(0, baseRaw, 0, baseSize);
                indirect.SetStorage(1, patchRaw, 0, patchSize);
                return indirect;
            }
            finally { entries.Dispose(); }
        }
        finally { nodes.Dispose(); }
    }

    public static IStorage CreateIvfcVerificationStorage(NcaFsHeader fsHeader, IStorage raw,
        IntegrityCheckLevel integrityCheckLevel)
    {
        NcaFsIntegrityInfoIvfc ivfc = fsHeader.GetIntegrityInfoIvfc();
        if (ivfc.LevelCount < 2 || ivfc.LevelCount > 7)
            throw new InvalidDataException($"invalid IVFC level count: {ivfc.LevelCount}");
        if (ivfc.MasterHash.Length == 0) throw new InvalidDataException("IVFC master hash is empty");
        raw.GetSize(out long rawSize).ThrowIfFailure();
        var levels = new IntegrityVerificationInfo[ivfc.LevelCount];
        levels[0] = new IntegrityVerificationInfo
        {
            Data = new MemoryStorage(ivfc.MasterHash.ToArray()),
            BlockSize = 0
        };
        for (int i = 1; i < ivfc.LevelCount; i++)
        {
            long offset = ivfc.GetLevelOffset(i - 1);
            long size = ivfc.GetLevelSize(i - 1);
            int blockOrder = ivfc.GetLevelBlockSize(i - 1);
            if (offset < 0 || size < 0 || blockOrder < 0 || blockOrder > 30)
                throw new InvalidDataException("invalid IVFC layer range or block order");
            if (offset > rawSize || size > rawSize - offset)
                throw new InvalidDataException($"IVFC layer {i - 1} is outside the reconstructed section");
            levels[i] = new IntegrityVerificationInfo
            {
                Data = raw.Slice(offset, size),
                BlockSize = 1 << blockOrder,
                Type = IntegrityStorageType.RomFs
            };
        }
        return new HierarchicalIntegrityVerificationStorage(levels, integrityCheckLevel, leaveOpen: true);
    }
}
