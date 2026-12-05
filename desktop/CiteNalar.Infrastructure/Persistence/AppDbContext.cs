using CiteNalar.Domain.Documents;
using CiteNalar.Domain.Library;
using CiteNalar.Domain.Projects;
using CiteNalar.Domain.Search;
using Microsoft.EntityFrameworkCore;

namespace CiteNalar.Infrastructure.Persistence;

/// <summary>
/// app.db — hanya ditulis oleh proses .NET (ADR-0003). Skema dibuat oleh <see cref="AppDatabase"/>
/// (skrip SQL berversi, docs/07); pemetaan di sini harus cocok dengan skrip itu (diuji round-trip).
/// </summary>
public sealed class AppDbContext(DbContextOptions<AppDbContext> options) : DbContext(options)
{
    public DbSet<ResearchProject> ResearchProjects => Set<ResearchProject>();
    public DbSet<SavedSearch> SavedSearches => Set<SavedSearch>();
    public DbSet<SearchRun> SearchRuns => Set<SearchRun>();
    public DbSet<ProjectDocument> Documents => Set<ProjectDocument>();
    public DbSet<VerificationJobRecord> VerificationJobs => Set<VerificationJobRecord>();
    public DbSet<VerificationResultRecord> VerificationResults => Set<VerificationResultRecord>();
    public DbSet<LibraryItem> LibraryItems => Set<LibraryItem>();

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        ArgumentNullException.ThrowIfNull(modelBuilder);
        modelBuilder.Entity<ResearchProject>(e =>
        {
            e.ToTable("research_projects");
            e.HasKey(p => p.Id);
            e.Property(p => p.Id).HasColumnName("id");
            e.Property(p => p.Title).HasColumnName("title").IsRequired().HasMaxLength(ResearchProject.MaxTitleLength);
            e.Property(p => p.Description).HasColumnName("description");
            e.Property(p => p.Status).HasColumnName("status").HasConversion<string>().IsRequired();
            e.Property(p => p.CreatedAt).HasColumnName("created_at");
            e.Property(p => p.UpdatedAt).HasColumnName("updated_at");
        });
        modelBuilder.Entity<LibraryItem>(e =>
        {
            e.ToTable("library_items");
            e.HasKey(x => x.Id);
            e.Property(x => x.Id).HasColumnName("id");
            e.Property(x => x.ProjectId).HasColumnName("project_id");
            e.Property(x => x.Doi).HasColumnName("doi");
            e.Property(x => x.Title).HasColumnName("title").IsRequired();
            e.Property(x => x.AuthorsJson).HasColumnName("authors_json").IsRequired();
            e.Property(x => x.Year).HasColumnName("year");
            e.Property(x => x.Venue).HasColumnName("venue");
            e.Property(x => x.DocumentType).HasColumnName("document_type");
            e.Property(x => x.IsOpenAccess).HasColumnName("is_open_access");
            e.Property(x => x.OaUrl).HasColumnName("oa_url");
            e.Property(x => x.Abstract).HasColumnName("abstract");
            e.Property(x => x.IdentifiersJson).HasColumnName("identifiers_json").IsRequired();
            e.Property(x => x.CitationCountsJson).HasColumnName("citation_counts_json").IsRequired();
            e.Property(x => x.SourcesJson).HasColumnName("sources_json").IsRequired();
            e.Property(x => x.RecordJson).HasColumnName("record_json").IsRequired();
            e.Property(x => x.Origin).HasColumnName("origin").IsRequired();
            e.Property(x => x.Collection).HasColumnName("collection");
            e.Property(x => x.TagsJson).HasColumnName("tags_json").IsRequired();
            e.Property(x => x.Note).HasColumnName("note");
            e.Property(x => x.AddedAt).HasColumnName("added_at");
            e.Property(x => x.UpdatedAt).HasColumnName("updated_at");
        });
        modelBuilder.Entity<SavedSearch>(e =>
        {
            e.ToTable("search_queries");
            e.HasKey(x => x.Id);
            e.Property(x => x.Id).HasColumnName("id");
            e.Property(x => x.Name).HasColumnName("name").IsRequired().HasMaxLength(SavedSearch.MaxNameLength);
            e.Property(x => x.QueryJson).HasColumnName("query_json").IsRequired();
            e.Property(x => x.ProvidersJson).HasColumnName("providers_json").IsRequired();
            e.Property(x => x.CreatedAt).HasColumnName("created_at");
            e.Property(x => x.UpdatedAt).HasColumnName("updated_at");
            e.Property(x => x.LastRunAt).HasColumnName("last_run_at");
            e.Property(x => x.RunCount).HasColumnName("run_count");
        });
        modelBuilder.Entity<SearchRun>(e =>
        {
            e.ToTable("search_history");
            e.HasKey(x => x.Id);
            e.Property(x => x.Id).HasColumnName("id");
            e.Property(x => x.SavedSearchId).HasColumnName("query_id");
            e.Property(x => x.ProjectId).HasColumnName("project_id");
            e.Property(x => x.TranslatedQueriesJson).HasColumnName("translated_queries_json").IsRequired();
            e.Property(x => x.ProviderStatusJson).HasColumnName("provider_status_json").IsRequired();
            e.Property(x => x.ResultCount).HasColumnName("result_count");
            e.Property(x => x.SnapshotRef).HasColumnName("snapshot_ref");
            e.Property(x => x.StartedAt).HasColumnName("started_at");
            e.Property(x => x.FinishedAt).HasColumnName("finished_at");
            e.HasOne<SavedSearch>().WithMany().HasForeignKey(x => x.SavedSearchId).OnDelete(DeleteBehavior.Cascade);
            e.HasOne<ResearchProject>().WithMany().HasForeignKey(x => x.ProjectId).OnDelete(DeleteBehavior.SetNull);
        });
        modelBuilder.Entity<ProjectDocument>(e =>
        {
            e.ToTable("documents");
            e.HasKey(x => x.Id);
            e.Property(x => x.Id).HasColumnName("id");
            e.Property(x => x.ProjectId).HasColumnName("project_id");
            e.Property(x => x.FileName).HasColumnName("file_name").IsRequired();
            e.Property(x => x.StoredPath).HasColumnName("stored_path").IsRequired();
            e.Property(x => x.Sha256).HasColumnName("sha256").IsRequired();
            e.Property(x => x.SizeBytes).HasColumnName("size_bytes");
            e.Property(x => x.Format).HasColumnName("format").IsRequired();
            e.Property(x => x.CreatedAt).HasColumnName("created_at");
            e.HasOne<ResearchProject>().WithMany().HasForeignKey(x => x.ProjectId).OnDelete(DeleteBehavior.Cascade);
        });
        modelBuilder.Entity<VerificationJobRecord>(e =>
        {
            e.ToTable("verification_jobs");
            e.HasKey(x => x.Id);
            e.Property(x => x.Id).HasColumnName("id");
            e.Property(x => x.ProjectId).HasColumnName("project_id");
            e.Property(x => x.DocumentId).HasColumnName("document_id");
            e.Property(x => x.EngineJobId).HasColumnName("engine_job_id");
            e.Property(x => x.PipelineVersion).HasColumnName("pipeline_version");
            e.Property(x => x.Method).HasColumnName("method");
            e.Property(x => x.ConfigJson).HasColumnName("config_json");
            e.Property(x => x.Status).HasColumnName("status");
            e.Property(x => x.Total).HasColumnName("total");
            e.Property(x => x.Done).HasColumnName("done");
            e.Property(x => x.CountsJson).HasColumnName("counts_json");
            e.Property(x => x.ModelsJson).HasColumnName("models_json");
            e.Property(x => x.StartedAt).HasColumnName("started_at");
            e.Property(x => x.FinishedAt).HasColumnName("finished_at");
            e.Property(x => x.Error).HasColumnName("error");
            e.HasOne<ResearchProject>().WithMany().HasForeignKey(x => x.ProjectId).OnDelete(DeleteBehavior.Cascade);
            e.HasOne<ProjectDocument>().WithMany().HasForeignKey(x => x.DocumentId).OnDelete(DeleteBehavior.SetNull);
        });
        modelBuilder.Entity<VerificationResultRecord>(e =>
        {
            e.ToTable("verification_results");
            e.HasKey(x => x.Id);
            e.Property(x => x.Id).HasColumnName("id");
            e.Property(x => x.JobId).HasColumnName("job_id");
            e.Property(x => x.CitationId).HasColumnName("citation_id");
            e.Property(x => x.Marker).HasColumnName("marker");
            e.Property(x => x.ClaimText).HasColumnName("claim_text");
            e.Property(x => x.ReferenceText).HasColumnName("reference_text");
            e.Property(x => x.FinalStatus).HasColumnName("final_status");
            e.Property(x => x.Confidence).HasColumnName("confidence");
            e.Property(x => x.Calibrated).HasColumnName("calibrated");
            e.Property(x => x.Explanation).HasColumnName("explanation");
            e.Property(x => x.ResultJson).HasColumnName("result_json");
            e.Property(x => x.VerifiedAt).HasColumnName("verified_at");
            e.HasOne<VerificationJobRecord>().WithMany().HasForeignKey(x => x.JobId).OnDelete(DeleteBehavior.Cascade);
        });
    }
}
