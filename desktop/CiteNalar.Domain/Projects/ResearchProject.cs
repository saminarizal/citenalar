namespace CiteNalar.Domain.Projects;

public enum ResearchProjectStatus
{
    Active,
    Archived,
}

/// <summary>Proyek penelitian di workspace (tabel research_projects, docs/07).</summary>
public sealed class ResearchProject
{
    public const int MaxTitleLength = 500;

    private ResearchProject()
    {
        Title = string.Empty;
    }

    public ResearchProject(string title, DateTimeOffset now, string? description = null)
    {
        Id = Guid.CreateVersion7(now);
        Title = NormalizeTitle(title);
        Description = description;
        CreatedAt = now;
        UpdatedAt = now;
        Status = ResearchProjectStatus.Active;
    }

    public Guid Id { get; private set; }
    public string Title { get; private set; }
    public string? Description { get; private set; }
    public ResearchProjectStatus Status { get; private set; }
    public DateTimeOffset CreatedAt { get; private set; }
    public DateTimeOffset UpdatedAt { get; private set; }

    public void Rename(string title, DateTimeOffset now)
    {
        EnsureActive();
        Title = NormalizeTitle(title);
        UpdatedAt = now;
    }

    public void Archive(DateTimeOffset now)
    {
        if (Status == ResearchProjectStatus.Archived)
        {
            return;
        }
        Status = ResearchProjectStatus.Archived;
        UpdatedAt = now;
    }

    private void EnsureActive()
    {
        if (Status == ResearchProjectStatus.Archived)
        {
            throw new InvalidOperationException("Archived project cannot be modified.");
        }
    }

    private static string NormalizeTitle(string title)
    {
        ArgumentNullException.ThrowIfNull(title);
        var trimmed = title.Trim();
        if (trimmed.Length == 0)
        {
            throw new ArgumentException("Title is required.", nameof(title));
        }
        if (trimmed.Length > MaxTitleLength)
        {
            throw new ArgumentException($"Title exceeds {MaxTitleLength} characters.", nameof(title));
        }
        return trimmed;
    }
}
