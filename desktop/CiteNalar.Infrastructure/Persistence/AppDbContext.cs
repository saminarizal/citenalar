using CiteNalar.Domain.Projects;
using Microsoft.EntityFrameworkCore;

namespace CiteNalar.Infrastructure.Persistence;

/// <summary>
/// app.db — hanya ditulis oleh proses .NET (ADR-0003). Phase 1 memuat tabel research_projects
/// untuk memvalidasi EF Core SQLite di Windows dan Mac Catalyst; tabel lain menyusul (docs/07).
/// </summary>
public sealed class AppDbContext(DbContextOptions<AppDbContext> options) : DbContext(options)
{
    public DbSet<ResearchProject> ResearchProjects => Set<ResearchProject>();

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
    }
}
