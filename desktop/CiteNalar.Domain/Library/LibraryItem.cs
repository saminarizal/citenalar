namespace CiteNalar.Domain.Library;

/// <summary>
/// Satu publikasi di pustaka referensi proyek. Disimpan apa adanya dari sumbernya (record_json) dan diringkas
/// ke kolom yang bisa dicari. Duplikat per proyek dicegah lewat DOI (lihat LibraryService).
/// </summary>
public sealed class LibraryItem
{
    public const int MaxTitleLength = 2000;
    public const int MaxNoteLength = 8000;

#pragma warning disable CS8618 // dipakai EF Core
    private LibraryItem() { }
#pragma warning restore CS8618

    public LibraryItem(Guid projectId, string origin, DateTimeOffset now)
    {
        if (projectId == Guid.Empty) { throw new ArgumentException("Proyek wajib.", nameof(projectId)); }
        ArgumentException.ThrowIfNullOrWhiteSpace(origin);
        Id = Guid.CreateVersion7(now);
        ProjectId = projectId;
        Origin = origin;
        Title = "";
        AuthorsJson = "[]";
        IdentifiersJson = "{}";
        CitationCountsJson = "[]";
        SourcesJson = "[]";
        RecordJson = "{}";
        TagsJson = "[]";
        AddedAt = now;
        UpdatedAt = now;
    }

    public Guid Id { get; private set; }
    public Guid ProjectId { get; private set; }
    public string? Doi { get; private set; }
    public string Title { get; private set; }
    public string AuthorsJson { get; private set; }
    public int? Year { get; private set; }
    public string? Venue { get; private set; }
    public string? DocumentType { get; private set; }
    public bool? IsOpenAccess { get; private set; }
    public string? OaUrl { get; private set; }
    public string? Abstract { get; private set; }
    public string IdentifiersJson { get; private set; }
    public string CitationCountsJson { get; private set; }
    public string SourcesJson { get; private set; }
    public string RecordJson { get; private set; }
    public string Origin { get; private set; }
    public string? Collection { get; private set; }
    public string TagsJson { get; private set; }
    public string? Note { get; private set; }
    public DateTimeOffset AddedAt { get; private set; }
    public DateTimeOffset UpdatedAt { get; private set; }

    /// <summary>Isi atau perbarui metadata bibliografis (dipanggil saat ditambah atau digabung dengan sumber lain).</summary>
    public void SetMetadata(string? doi, string title, string authorsJson, int? year, string? venue, string? documentType,
        bool? isOpenAccess, string? oaUrl, string? abstractText, string identifiersJson, string citationCountsJson,
        string sourcesJson, string recordJson, DateTimeOffset now)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(title);
        Doi = string.IsNullOrWhiteSpace(doi) ? null : doi.Trim().ToLowerInvariant();
        Title = title.Length > MaxTitleLength ? title[..MaxTitleLength] : title;
        AuthorsJson = authorsJson;
        Year = year;
        Venue = venue;
        DocumentType = documentType;
        IsOpenAccess = isOpenAccess;
        OaUrl = oaUrl;
        Abstract = abstractText;
        IdentifiersJson = identifiersJson;
        CitationCountsJson = citationCountsJson;
        SourcesJson = sourcesJson;
        RecordJson = recordJson;
        UpdatedAt = now;
    }

    public void Organize(string? collection, string tagsJson, string? note, DateTimeOffset now)
    {
        Collection = string.IsNullOrWhiteSpace(collection) ? null : collection.Trim();
        TagsJson = tagsJson;
        Note = string.IsNullOrWhiteSpace(note) ? null : (note.Length > MaxNoteLength ? note[..MaxNoteLength] : note);
        UpdatedAt = now;
    }
}
