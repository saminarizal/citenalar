using System.Text.Json;
using CiteNalar.Domain.Documents;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Verification;

/// <summary>Satu baris tinjauan pemetaan (sitasi × referensi) yang dapat diedit pengguna sebelum verifikasi.</summary>
public sealed class MappingRow
{
    public required string CitationId { get; init; }
    public required string Marker { get; init; }
    public required string Claim { get; init; }
    public required string Context { get; init; }
    public required string MapStatus { get; init; }
    public IReadOnlyList<string> Candidates { get; init; } = [];
    public string? ReferenceId { get; set; }
    public bool Include { get; set; } = true;
}

/// <summary>Membangun permintaan verifikasi dari hasil ekstraksi + koreksi pengguna, dan menyimpan hasil ke app.db.</summary>
public sealed class VerificationService(IWorkspaceStore store, TimeProvider? clock = null)
{
    private static readonly VerificationJsonContext Json = VerificationJsonContext.Default;
    private readonly TimeProvider _clock = clock ?? TimeProvider.System;

    public static List<MappingRow> CreateRows(ExtractionDto extraction)
    {
        ArgumentNullException.ThrowIfNull(extraction);
        var byId = extraction.Citations.ToDictionary(c => c.Id);
        var rows = new List<MappingRow>();
        foreach (var claim in extraction.Claims)
        {
            var c = byId[claim.CitationId];
            var refs = claim.ReferenceIds.Count > 0 ? claim.ReferenceIds.Select(r => (string?)r).ToList() : [null];
            foreach (var rid in refs)
            {
                rows.Add(new MappingRow
                {
                    CitationId = claim.CitationId,
                    Marker = c.Marker,
                    Claim = claim.Text,
                    Context = claim.Context,
                    MapStatus = c.MapStatus,
                    Candidates = c.Candidates,
                    ReferenceId = rid,
                    Include = rid is not null,
                });
            }
        }
        return rows;
    }

    /// <summary>Baris yang disertakan dan memiliki referensi → klaim engine. ID unik per pasangan sitasi×referensi.</summary>
    public static List<VerifyClaimDto> BuildClaims(IEnumerable<MappingRow> rows, IReadOnlyDictionary<string, ReferenceEntryDto> references)
    {
        ArgumentNullException.ThrowIfNull(rows);
        ArgumentNullException.ThrowIfNull(references);
        var selected = rows.Where(r => r.Include && r.ReferenceId is not null && references.ContainsKey(r.ReferenceId)).ToList();
        var perCitation = selected.GroupBy(r => r.CitationId).ToDictionary(g => g.Key, g => g.Count());
        var seen = new HashSet<string>(StringComparer.Ordinal);
        var claims = new List<VerifyClaimDto>();
        foreach (var r in selected)
        {
            var id = perCitation[r.CitationId] > 1 ? $"{r.CitationId}:{r.ReferenceId}" : r.CitationId;
            if (!seen.Add(id))
            {
                continue; // pengguna memilih referensi yang sama dua kali untuk satu sitasi
            }
            var e = references[r.ReferenceId!];
            claims.Add(new VerifyClaimDto(id, r.Claim, r.Context, r.Marker, e.Id, new ReferenceInputDto
            {
                Raw = e.Raw, Doi = Blank(e.Doi), Title = Blank(e.Title), Authors = e.Authors, Year = Blank(e.Year), Venue = Blank(e.Venue),
            }));
        }
        return claims;
    }

    private static string? Blank(string? s) => string.IsNullOrWhiteSpace(s) ? null : s.Trim();

    public async Task<VerificationJobRecord> RecordStartAsync(Guid projectId, Guid? documentId, VerifyRequestDto request,
        VerifyJobStatusDto status, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(request);
        ArgumentNullException.ThrowIfNull(status);
        var job = new VerificationJobRecord(projectId, documentId, status.JobId, status.PipelineVersion, status.Method,
            JsonSerializer.Serialize(request.Config, Json.PipelineConfigDto), status.Total, _clock.GetUtcNow());
        await store.AddJobAsync(job, ct).ConfigureAwait(false);
        return job;
    }

    public async Task RecordFinishAsync(VerificationJobRecord job, VerifyJobStatusDto status, IReadOnlyList<ItemResultDto> items,
        IReadOnlyDictionary<string, VerifyClaimDto> claims, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(job);
        ArgumentNullException.ThrowIfNull(status);
        ArgumentNullException.ThrowIfNull(items);
        ArgumentNullException.ThrowIfNull(claims);
        var now = _clock.GetUtcNow();
        var records = new List<VerificationResultRecord>();
        foreach (var it in items)
        {
            claims.TryGetValue(it.CitationId, out var claim);
            var res = it.Result;
            records.Add(new VerificationResultRecord(job.Id, it.CitationId, it.Marker, claim?.Claim ?? res?.Claim ?? "",
                claim?.Reference.Title ?? claim?.Reference.Raw,
                res?.Decision.FinalStatus ?? "error", res?.Decision.Confidence, res?.Decision.Calibrated ?? false,
                res?.Explanation.Text ?? (it.Error?.ToString() ?? ""), JsonSerializer.Serialize(it, Json.ItemResultDto), now));
        }
        await store.AddResultsAsync(records, ct).ConfigureAwait(false);
        job.Finish(status.State, status.Done,
            JsonSerializer.Serialize(new Dictionary<string, int>(status.Counts), Json.DictionaryStringInt32),
            JsonSerializer.Serialize(new Dictionary<string, string>(status.Models), Json.DictionaryStringString), now, status.Error);
        await store.UpdateJobAsync(job, ct).ConfigureAwait(false);
    }

    /// <summary>Tutup job yang terhenti di tengah jalan (engine berhenti, job hilang) sebagai gagal dengan alasan.</summary>
    public async Task RecordInterruptedAsync(VerificationJobRecord job, string reason, int? done = null, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(job);
        job.Finish("failed", done ?? job.Done, job.CountsJson, job.ModelsJson, _clock.GetUtcNow(), reason);
        await store.UpdateJobAsync(job, ct).ConfigureAwait(false);
    }

    /// <summary>
    /// Saat aplikasi dimulai belum ada job yang dipantau, sehingga job app.db yang masih "berjalan" berasal dari sesi
    /// sebelumnya yang tertutup; job engine-nya sudah hilang bersama proses engine. Ditandai gagal agar tidak menggantung.
    /// </summary>
    /// <param name="startedBefore">Hanya job yang dimulai sebelum waktu ini (awal sesi), agar job baru tidak ikut tertutup.</param>
    public async Task<int> MarkOrphanedJobsAsync(string reason, DateTimeOffset startedBefore, CancellationToken ct = default)
    {
        var open = (await store.ListAllJobsAsync(ct).ConfigureAwait(false))
            .Where(j => j.FinishedAt is null && j.StartedAt < startedBefore).ToList();
        foreach (var job in open)
        {
            await RecordInterruptedAsync(job, reason, null, ct).ConfigureAwait(false);
        }
        return open.Count;
    }

    public static ItemResultDto? ParseResult(VerificationResultRecord record)
    {
        ArgumentNullException.ThrowIfNull(record);
        try
        {
            return JsonSerializer.Deserialize(record.ResultJson, Json.ItemResultDto);
        }
        catch (JsonException)
        {
            return null;
        }
    }

    public Task<IReadOnlyList<VerificationJobRecord>> ListJobsAsync(Guid projectId, CancellationToken ct = default) =>
        store.ListJobsAsync(projectId, ct);

    public Task<IReadOnlyList<VerificationResultRecord>> ListResultsAsync(Guid jobId, CancellationToken ct = default) =>
        store.ListResultsAsync(jobId, ct);
}
