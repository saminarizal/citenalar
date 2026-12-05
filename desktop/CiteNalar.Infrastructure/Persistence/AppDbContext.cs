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
    }
}
