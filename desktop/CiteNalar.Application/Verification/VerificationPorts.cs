using CiteNalar.Domain.Documents;
using CiteNalar.Domain.Projects;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Verification;

/// <summary>Port: dokumen, job verifikasi, dan model di AI Engine (docs/08 §3).</summary>
public interface IVerificationClient
{
    Task<ParseResultDto> ParseAsync(ParseRequestDto request, CancellationToken ct = default);
    Task<VerifyJobStatusDto> StartAsync(VerifyRequestDto request, CancellationToken ct = default);
    Task<VerifyJobStatusDto> GetStatusAsync(string jobId, CancellationToken ct = default);
    Task<VerifyResultsPageDto> GetResultsAsync(string jobId, int offset, int limit, CancellationToken ct = default);
    Task<VerifyJobStatusDto> CancelAsync(string jobId, CancellationToken ct = default);
    Task<byte[]> GetReportAsync(string jobId, string format, string lang, CancellationToken ct = default);
    Task<AnnotateResultDto> AnnotateDocxAsync(AnnotateRequestDto request, CancellationToken ct = default);
    Task<ModelsDto> GetModelsAsync(CancellationToken ct = default);
    Task<ModelStateDto> DownloadModelAsync(string modelId, CancellationToken ct = default);
    Task<ModelVerifyDto> VerifyModelAsync(string modelId, CancellationToken ct = default);
    Task<ModelDeleteDto> DeleteModelAsync(string modelId, CancellationToken ct = default);
    Task<ActiveModelsDto> SetActiveModelsAsync(SetActiveModelsDto request, CancellationToken ct = default);

    // Peringkat jurnal (kuartil SJR dari CSV SCImago yang diimpor pengguna; akreditasi SINTA dari laman SINTA)
    Task<JournalRankStatusDto> GetJournalRankStatusAsync(CancellationToken ct = default);
    Task<SjrInfoDto> ImportSjrAsync(SjrUploadDto upload, CancellationToken ct = default);
    Task DeleteSjrAsync(CancellationToken ct = default);
    Task<JournalRankLookupDto> LookupJournalRanksAsync(JournalRankLookupRequestDto request, CancellationToken ct = default);
    Task ClearSintaCacheAsync(CancellationToken ct = default);
}

/// <summary>Port: penyimpanan berkas dokumen di folder data engine (path relatif, anti path traversal).</summary>
public interface IDocumentStorage
{
    /// <returns>Path relatif terhadap folder data engine, mis. "documents/ab12….pdf".</returns>
    Task<string> SaveAsync(Stream content, string sha256, string extension, CancellationToken ct = default);
    bool Delete(string relativePath);
}

/// <summary>Port: app.db untuk proyek, dokumen, dan hasil verifikasi.</summary>
public interface IWorkspaceStore
{
    Task<IReadOnlyList<ResearchProject>> ListProjectsAsync(CancellationToken ct = default);
    Task<ResearchProject?> GetProjectAsync(Guid id, CancellationToken ct = default);
    Task AddProjectAsync(ResearchProject project, CancellationToken ct = default);
    Task UpdateProjectAsync(ResearchProject project, CancellationToken ct = default);

    Task<IReadOnlyList<ProjectDocument>> ListDocumentsAsync(Guid projectId, CancellationToken ct = default);
    Task<ProjectDocument?> GetDocumentAsync(Guid id, CancellationToken ct = default);
    Task<ProjectDocument?> FindDocumentAsync(Guid projectId, string sha256, CancellationToken ct = default);
    Task AddDocumentAsync(ProjectDocument document, CancellationToken ct = default);
    Task<bool> DeleteDocumentAsync(Guid id, CancellationToken ct = default);

    Task AddJobAsync(VerificationJobRecord job, CancellationToken ct = default);
    Task UpdateJobAsync(VerificationJobRecord job, CancellationToken ct = default);
    Task<IReadOnlyList<VerificationJobRecord>> ListJobsAsync(Guid projectId, CancellationToken ct = default);
    Task<VerificationJobRecord?> GetJobAsync(Guid id, CancellationToken ct = default);
    Task AddResultsAsync(IReadOnlyList<VerificationResultRecord> results, CancellationToken ct = default);
    Task<IReadOnlyList<VerificationResultRecord>> ListResultsAsync(Guid jobId, CancellationToken ct = default);
    Task<IReadOnlyDictionary<string, int>> CountResultsByStatusAsync(CancellationToken ct = default);
    Task<(int Projects, int Documents, int Jobs)> CountsAsync(CancellationToken ct = default);

    /// <summary>
    /// Distribusi status dari job selesai TERAKHIR per dokumen (job tanpa dokumen dihitung sendiri), sehingga
    /// verifikasi ulang dokumen yang sama tidak menggandakan hitungan (docs/27 §3).
    /// </summary>
    Task<IReadOnlyDictionary<string, int>> CountLatestResultsByStatusAsync(CancellationToken ct = default);

    /// <summary>
    /// Job selesai TERAKHIR per dokumen beserta hasilnya (job tanpa dokumen berdiri sendiri), untuk analitik,
    /// evidence explorer, dan laporan. projectId null = semua proyek.
    /// </summary>
    Task<IReadOnlyList<LatestJobResults>> ListLatestJobResultsAsync(Guid? projectId, CancellationToken ct = default);

    /// <summary>Semua dokumen dan job lintas proyek — untuk ringkasan Dashboard dan log aktivitas.</summary>
    Task<IReadOnlyList<ProjectDocument>> ListAllDocumentsAsync(CancellationToken ct = default);
    Task<IReadOnlyList<VerificationJobRecord>> ListAllJobsAsync(CancellationToken ct = default);
}

/// <summary>Satu job selesai terakhir untuk satu dokumen, dengan hasil per sitasinya.</summary>
public sealed record LatestJobResults(VerificationJobRecord Job, IReadOnlyList<VerificationResultRecord> Results);
