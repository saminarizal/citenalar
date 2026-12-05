namespace CiteNalar.Domain.Documents;

/// <summary>Dokumen dalam proyek (tabel documents, docs/07). File disimpan di folder data engine.</summary>
public sealed class ProjectDocument
{
    private ProjectDocument()
    {
        FileName = string.Empty;
        StoredPath = string.Empty;
        Sha256 = string.Empty;
        Format = string.Empty;
    }

    public ProjectDocument(Guid projectId, string fileName, string storedPath, string sha256, long sizeBytes, string format,
        DateTimeOffset now)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(fileName);
        ArgumentException.ThrowIfNullOrWhiteSpace(storedPath);
        if (Path.IsPathRooted(storedPath) || storedPath.Contains("..", StringComparison.Ordinal))
        {
            throw new ArgumentException("Stored path must be relative to the engine data directory.", nameof(storedPath));
        }
        Id = Guid.CreateVersion7(now);
        ProjectId = projectId;
        FileName = fileName;
        StoredPath = storedPath;
        Sha256 = sha256;
        SizeBytes = sizeBytes;
        Format = format;
        CreatedAt = now;
    }

    public Guid Id { get; private set; }
    public Guid ProjectId { get; private set; }
    public string FileName { get; private set; }
    public string StoredPath { get; private set; }
    public string Sha256 { get; private set; }
    public long SizeBytes { get; private set; }
    public string Format { get; private set; }
    public DateTimeOffset CreatedAt { get; private set; }
}

/// <summary>Satu job verifikasi (tabel verification_jobs). Hasil per sitasi di <see cref="VerificationResultRecord"/>.</summary>
public sealed class VerificationJobRecord
{
    private VerificationJobRecord()
    {
        EngineJobId = string.Empty;
        PipelineVersion = string.Empty;
        Method = string.Empty;
        ConfigJson = string.Empty;
        Status = string.Empty;
        CountsJson = "{}";
        ModelsJson = "{}";
    }

    public VerificationJobRecord(Guid projectId, Guid? documentId, string engineJobId, string pipelineVersion, string method,
        string configJson, int total, DateTimeOffset startedAt)
    {
        Id = Guid.CreateVersion7(startedAt);
        ProjectId = projectId;
        DocumentId = documentId;
        EngineJobId = engineJobId;
        PipelineVersion = pipelineVersion;
        Method = method;
        ConfigJson = configJson;
        Status = "running";
        Total = total;
        StartedAt = startedAt;
        CountsJson = "{}";
        ModelsJson = "{}";
    }

    public Guid Id { get; private set; }
    public Guid ProjectId { get; private set; }
    public Guid? DocumentId { get; private set; }
    public string EngineJobId { get; private set; }
    public string PipelineVersion { get; private set; }
    public string Method { get; private set; }
    public string ConfigJson { get; private set; }
    public string Status { get; private set; }
    public int Total { get; private set; }
    public int Done { get; private set; }
    public string CountsJson { get; private set; }
    public string ModelsJson { get; private set; }
    public DateTimeOffset StartedAt { get; private set; }
    public DateTimeOffset? FinishedAt { get; private set; }
    public string? Error { get; private set; }

    public void Finish(string status, int done, string countsJson, string modelsJson, DateTimeOffset finishedAt, string? error)
    {
        Status = status;
        Done = done;
        CountsJson = countsJson;
        ModelsJson = modelsJson;
        FinishedAt = finishedAt;
        Error = error;
    }
}

/// <summary>Hasil satu sitasi (tabel verification_results). <c>ResultJson</c> = respons engine lengkap (evidence, NLI, model).</summary>
public sealed class VerificationResultRecord
{
    private VerificationResultRecord()
    {
        CitationId = string.Empty;
        ClaimText = string.Empty;
        FinalStatus = string.Empty;
        Explanation = string.Empty;
        ResultJson = string.Empty;
    }

    public VerificationResultRecord(Guid jobId, string citationId, string? marker, string claimText, string? referenceText,
        string finalStatus, double? confidence, bool calibrated, string explanation, string resultJson, DateTimeOffset verifiedAt)
    {
        Id = Guid.CreateVersion7(verifiedAt);
        JobId = jobId;
        CitationId = citationId;
        Marker = marker;
        ClaimText = claimText;
        ReferenceText = referenceText;
        FinalStatus = finalStatus;
        Confidence = confidence;
        Calibrated = calibrated;
        Explanation = explanation;
        ResultJson = resultJson;
        VerifiedAt = verifiedAt;
    }

    public Guid Id { get; private set; }
    public Guid JobId { get; private set; }
    public string CitationId { get; private set; }
    public string? Marker { get; private set; }
    public string ClaimText { get; private set; }
    public string? ReferenceText { get; private set; }
    public string FinalStatus { get; private set; }
    public double? Confidence { get; private set; }
    public bool Calibrated { get; private set; }
    public string Explanation { get; private set; }
    public string ResultJson { get; private set; }
    public DateTimeOffset VerifiedAt { get; private set; }
}
