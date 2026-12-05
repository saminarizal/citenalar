using CiteNalar.Shared.Engine;

namespace CiteNalar.Desktop.Components.Shared;

/// <summary>Satu sitasi di ruang kerja verifikasi. <see cref="Load"/> dipanggil saat dipilih (hasil riwayat diurai malas).</summary>
public sealed record CitationEntry(
    string Key,
    string? Marker,
    string? Claim,
    string? ReferenceText,
    string Status,
    Func<ItemResultDto?> Load);
