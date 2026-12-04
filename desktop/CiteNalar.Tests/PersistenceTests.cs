using CiteNalar.Domain.Projects;
using CiteNalar.Infrastructure.Persistence;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;

namespace CiteNalar.Tests;

public sealed class PersistenceTests : IDisposable
{
    private readonly SqliteConnection _connection = new("Data Source=:memory:");

    public PersistenceTests() => _connection.Open();

    public void Dispose() => _connection.Dispose();

    private AppDbContext NewContext() =>
        new(new DbContextOptionsBuilder<AppDbContext>().UseSqlite(_connection).Options);

    [Fact]
    public async Task Project_roundtrips_through_sqlite()
    {
        var now = DateTimeOffset.UtcNow;
        Guid id;
        await using (var db = NewContext())
        {
            await db.Database.EnsureCreatedAsync();
            var project = new ResearchProject("Citation hallucination study", now, "Phase 1 smoke test");
            db.ResearchProjects.Add(project);
            await db.SaveChangesAsync();
            id = project.Id;
        }

        await using (var db = NewContext())
        {
            var loaded = await db.ResearchProjects.SingleAsync(p => p.Id == id);
            Assert.Equal("Citation hallucination study", loaded.Title);
            Assert.Equal(ResearchProjectStatus.Active, loaded.Status);
        }
    }
}
