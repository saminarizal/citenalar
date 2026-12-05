using System.Globalization;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;

namespace CiteNalar.Infrastructure.Persistence;

/// <summary>
/// Skema app.db sebagai skrip SQL berversi (tabel <c>schema_version</c>). Dipilih alih-alih EF
/// migrations karena skripnya dapat dibaca langsung terhadap docs/07, tidak butuh tool dotnet-ef,
/// dan diuji round-trip terhadap model EF. Skrip yang sudah dirilis tidak boleh diubah — tambah versi baru.
/// </summary>
public static class AppDatabase
{
    public static readonly IReadOnlyList<(int Version, string Sql)> Migrations =
    [
        (1, """
            CREATE TABLE IF NOT EXISTS research_projects (
              id TEXT NOT NULL PRIMARY KEY,
              title TEXT NOT NULL,
              description TEXT,
              status TEXT NOT NULL,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );
            """),
        (2, """
            CREATE TABLE search_queries (
              id TEXT NOT NULL PRIMARY KEY,
              name TEXT NOT NULL,
              query_json TEXT NOT NULL,
              providers_json TEXT NOT NULL,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL,
              last_run_at TEXT,
              run_count INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE search_history (
              id TEXT NOT NULL PRIMARY KEY,
              project_id TEXT REFERENCES research_projects(id) ON DELETE SET NULL,
              query_id TEXT NOT NULL REFERENCES search_queries(id) ON DELETE CASCADE,
              translated_queries_json TEXT NOT NULL,
              provider_status_json TEXT NOT NULL,
              result_count INTEGER NOT NULL,
              snapshot_ref TEXT,
              started_at TEXT NOT NULL,
              finished_at TEXT
            );
            CREATE INDEX ix_search_history_query ON search_history(query_id);
            """),
        (3, """
            CREATE TABLE documents (
              id TEXT NOT NULL PRIMARY KEY,
              project_id TEXT NOT NULL REFERENCES research_projects(id) ON DELETE CASCADE,
              file_name TEXT NOT NULL,
              stored_path TEXT NOT NULL,
              sha256 TEXT NOT NULL,
              size_bytes INTEGER NOT NULL,
              format TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            CREATE UNIQUE INDEX ux_documents_project_sha ON documents(project_id, sha256);
            CREATE TABLE verification_jobs (
              id TEXT NOT NULL PRIMARY KEY,
              project_id TEXT NOT NULL REFERENCES research_projects(id) ON DELETE CASCADE,
              document_id TEXT REFERENCES documents(id) ON DELETE SET NULL,
              engine_job_id TEXT NOT NULL,
              pipeline_version TEXT NOT NULL,
              method TEXT NOT NULL,
              config_json TEXT NOT NULL,
              status TEXT NOT NULL,
              total INTEGER NOT NULL,
              done INTEGER NOT NULL DEFAULT 0,
              counts_json TEXT NOT NULL DEFAULT '{}',
              models_json TEXT NOT NULL DEFAULT '{}',
              started_at TEXT NOT NULL,
              finished_at TEXT,
              error TEXT
            );
            CREATE INDEX ix_verification_jobs_project ON verification_jobs(project_id);
            CREATE TABLE verification_results (
              id TEXT NOT NULL PRIMARY KEY,
              job_id TEXT NOT NULL REFERENCES verification_jobs(id) ON DELETE CASCADE,
              citation_id TEXT NOT NULL,
              marker TEXT,
              claim_text TEXT NOT NULL,
              reference_text TEXT,
              final_status TEXT NOT NULL CHECK (final_status IN
                ('supported','unsupported','contradictory','invalid_metadata','irrelevant_citation',
                 'suspected_fabricated','unverified','insufficient_evidence','error')),
              confidence REAL,
              calibrated INTEGER NOT NULL DEFAULT 0,
              explanation TEXT NOT NULL,
              result_json TEXT NOT NULL,
              verified_at TEXT NOT NULL
            );
            CREATE INDEX ix_verification_results_job ON verification_results(job_id);
            CREATE INDEX ix_verification_results_status ON verification_results(final_status);
            """),
        (4, """
            CREATE TABLE library_items (
              id TEXT NOT NULL PRIMARY KEY,
              project_id TEXT NOT NULL REFERENCES research_projects(id) ON DELETE CASCADE,
              doi TEXT,
              title TEXT NOT NULL,
              authors_json TEXT NOT NULL DEFAULT '[]',
              year INTEGER,
              venue TEXT,
              document_type TEXT,
              is_open_access INTEGER,
              oa_url TEXT,
              abstract TEXT,
              identifiers_json TEXT NOT NULL DEFAULT '{}',
              citation_counts_json TEXT NOT NULL DEFAULT '[]',
              sources_json TEXT NOT NULL DEFAULT '[]',
              record_json TEXT NOT NULL,
              origin TEXT NOT NULL,
              collection TEXT,
              tags_json TEXT NOT NULL DEFAULT '[]',
              note TEXT,
              added_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );
            CREATE INDEX ix_library_items_project ON library_items(project_id);
            CREATE UNIQUE INDEX ux_library_items_project_doi ON library_items(project_id, doi) WHERE doi IS NOT NULL;
            """),
    ];

    public static int LatestVersion => Migrations[^1].Version;

    /// <summary>Terapkan migrasi yang belum ada, masing-masing dalam transaksi. Aman dipanggil berulang.</summary>
    public static async Task MigrateAsync(AppDbContext db, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(db);
        await db.Database.OpenConnectionAsync(ct).ConfigureAwait(false);
        try
        {
            var conn = (SqliteConnection)db.Database.GetDbConnection();
            await ExecAsync(conn, null, "PRAGMA foreign_keys = ON;", ct).ConfigureAwait(false);
            await ExecAsync(conn, null,
                "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL PRIMARY KEY, applied_at TEXT NOT NULL);",
                ct).ConfigureAwait(false);
            var current = await CurrentVersionAsync(conn, ct).ConfigureAwait(false);
            foreach (var (version, sql) in Migrations.Where(m => m.Version > current).OrderBy(m => m.Version))
            {
                using var tx = conn.BeginTransaction();
                await ExecAsync(conn, tx, sql, ct).ConfigureAwait(false);
                using var cmd = conn.CreateCommand();
                cmd.Transaction = tx;
                cmd.CommandText = "INSERT INTO schema_version(version, applied_at) VALUES ($v, $t);";
                cmd.Parameters.AddWithValue("$v", version);
                cmd.Parameters.AddWithValue("$t", DateTimeOffset.UtcNow.ToString("O", CultureInfo.InvariantCulture));
                await cmd.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
                tx.Commit();
            }
        }
        finally
        {
            await db.Database.CloseConnectionAsync().ConfigureAwait(false);
        }
    }

    public static async Task<int> CurrentVersionAsync(SqliteConnection conn, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(conn);
        using var cmd = conn.CreateCommand();
        cmd.CommandText = "SELECT COALESCE(MAX(version), 0) FROM schema_version;";
        var result = await cmd.ExecuteScalarAsync(ct).ConfigureAwait(false);
        return Convert.ToInt32(result, CultureInfo.InvariantCulture);
    }

    private static async Task ExecAsync(SqliteConnection conn, SqliteTransaction? tx, string sql, CancellationToken ct)
    {
        using var cmd = conn.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = sql;
        await cmd.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
    }
}
