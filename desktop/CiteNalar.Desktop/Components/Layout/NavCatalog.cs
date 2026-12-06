using MudBlazor;

namespace CiteNalar.Desktop.Components.Layout;

/// <summary>
/// Struktur navigasi (docs/27 §2). Hanya halaman yang benar-benar berfungsi yang punya tautan;
/// fitur yang belum dibuat tercantum di <see cref="Planned"/> tanpa tautan.
/// </summary>
public static class NavCatalog
{
    public sealed record NavItem(string Href, string Title, string Icon, string Group, string? Keywords = null, bool ExactMatch = false);

    public sealed record NavGroup(string Title, IReadOnlyList<NavItem> Items);

    public static readonly IReadOnlyList<NavGroup> Groups =
    [
        new("Ringkasan",
        [
            new("", "Dashboard", Icons.Material.Rounded.SpaceDashboard, "Ringkasan", "beranda ringkasan statistik", ExactMatch: true),
        ]),
        new("Temukan",
        [
            new("search", "Pencarian akademik", Icons.Material.Rounded.Search, "Temukan", "cari publikasi doi jurnal crossref openalex"),
            new("authors", "Profil penulis", Icons.Material.Rounded.PersonSearch, "Temukan", "orcid h-index peneliti dosen karya"),
            new("history", "Riwayat pencarian", Icons.Material.Rounded.History, "Temukan", "query tersimpan"),
        ]),
        new("Workspace",
        [
            new("projects", "Proyek riset", Icons.Material.Rounded.FolderOpen, "Workspace", "workspace"),
            new("documents", "Dokumen", Icons.Material.Rounded.Description, "Workspace", "impor pdf docx naskah"),
            new("library", "Pustaka referensi", Icons.Material.Rounded.LibraryBooks, "Workspace", "bibtex ris zotero mendeley koleksi tag referensi"),
        ]),
        new("Integritas riset",
        [
            new("verify", "Verifikasi sitasi", Icons.Material.Rounded.FactCheck, "Integritas riset", "cek referensi klaim bukti halusinasi fabrikasi", ExactMatch: true),
            new("recommend", "Rekomendasi sitasi", Icons.Material.Rounded.TipsAndUpdates, "Integritas riset", "cari sitasi pendukung pengganti referensi klaim saran"),
            new("evidence", "Evidence explorer", Icons.Material.Rounded.ManageSearch, "Integritas riset", "bukti potongan abstrak nli"),
            new("verify/history", "Riwayat verifikasi", Icons.Material.Rounded.Rule, "Integritas riset", "hasil job"),
        ]),
        new("Analitik",
        [
            new("analytics/citations", "Analitik sitasi", Icons.Material.Rounded.PieChart, "Analitik", "status masalah metadata referensi bermasalah"),
            new("analytics/bibliometrics", "Analitik bibliometrik", Icons.Material.Rounded.BarChart, "Analitik", "h-index venue penulis tahun publikasi tren"),
            new("reports", "Laporan riset", Icons.Material.Rounded.Summarize, "Analitik", "ekspor laporan docx html csv pembimbing"),
        ]),
        new("Sistem",
        [
            new("settings/models", "Model AI", Icons.Material.Rounded.Psychology, "Sistem", "nli embedding unduh model"),
            new("settings/academic-apis", "API akademik", Icons.Material.Rounded.Hub, "Sistem", "kunci api elsevier scopus semantic scholar provider"),
            new("settings", "Pengaturan", Icons.Material.Rounded.Tune, "Sistem", "tema tampilan data folder", ExactMatch: true),
            new("activity", "Log aktivitas", Icons.Material.Rounded.Timeline, "Sistem", "riwayat kejadian"),
            new("about", "Tentang CiteNalar", Icons.Material.Rounded.Info, "Sistem", "versi lisensi"),
        ]),
    ];

    /// <summary>Fitur yang direncanakan — tidak punya halaman, tidak bisa diklik.</summary>
    public static readonly IReadOnlyList<string> Planned =
    [
        "Dataset", "Eksperimen", "Evaluasi model & ablasi",
    ];

    public static IEnumerable<NavItem> All => Groups.SelectMany(g => g.Items);

    /// <summary>Halaman untuk path relatif (tanpa query) — dipakai breadcrumb.</summary>
    public static NavItem? Find(string relativePath)
    {
        var path = relativePath.Split('?', '#')[0].Trim('/');
        return All.Where(i => i.ExactMatch ? path == i.Href : path == i.Href || path.StartsWith(i.Href + "/", StringComparison.Ordinal))
            .OrderByDescending(i => i.Href.Length)
            .FirstOrDefault();
    }
}
