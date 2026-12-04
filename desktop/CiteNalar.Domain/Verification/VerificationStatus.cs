namespace CiteNalar.Domain.Verification;

/// <summary>
/// Status final verifikasi sitasi (docs/14 §5). "Tidak ditemukan" tidak sama dengan "palsu":
/// <see cref="SuspectedFabricated"/> hanya dipakai bila ada ≥2 indikator independen.
/// </summary>
public enum VerificationStatus
{
    Supported,
    Unsupported,
    Contradictory,
    InvalidMetadata,
    IrrelevantCitation,
    SuspectedFabricated,
    Unverified,
    InsufficientEvidence,
}

public static class VerificationStatusExtensions
{
    /// <summary>Status netral = sistem abstain; UI tidak boleh menampilkannya sebagai kesalahan.</summary>
    public static bool IsAbstention(this VerificationStatus status) =>
        status is VerificationStatus.Unverified or VerificationStatus.InsufficientEvidence;

    /// <summary>Nilai snake_case yang dipakai kontrak API engine dan kolom DB.</summary>
    public static string ToWireValue(this VerificationStatus status) => status switch
    {
        VerificationStatus.Supported => "supported",
        VerificationStatus.Unsupported => "unsupported",
        VerificationStatus.Contradictory => "contradictory",
        VerificationStatus.InvalidMetadata => "invalid_metadata",
        VerificationStatus.IrrelevantCitation => "irrelevant_citation",
        VerificationStatus.SuspectedFabricated => "suspected_fabricated",
        VerificationStatus.Unverified => "unverified",
        VerificationStatus.InsufficientEvidence => "insufficient_evidence",
        _ => throw new ArgumentOutOfRangeException(nameof(status), status, null),
    };
}
