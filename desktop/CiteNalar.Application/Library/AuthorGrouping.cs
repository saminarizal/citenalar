using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Library;

/// <summary>Satu orang menurut pengguna: kandidat yang berbagi ORCID digabung otomatis; lainnya berdiri sendiri.</summary>
public sealed record AuthorGroup(string Key, string Name, string? Orcid, IReadOnlyList<AuthorCandidateDto> Members)
{
    public IEnumerable<string> Affiliations => Members.SelectMany(m => m.Affiliations).Distinct(StringComparer.OrdinalIgnoreCase);
    public IEnumerable<string> Topics => Members.SelectMany(m => m.Topics).Distinct(StringComparer.OrdinalIgnoreCase);
}

public static class AuthorGrouping
{
    /// <summary>
    /// Gabung hanya lewat ORCID yang sama. Nama yang sama tanpa ORCID TIDAK digabung: pengguna yang memutuskan
    /// (nama sama ≠ orang sama). Urutan: kelompok dengan lebih banyak karya lebih dulu.
    /// </summary>
    public static IReadOnlyList<AuthorGroup> Group(IEnumerable<AuthorCandidateDto> candidates)
    {
        ArgumentNullException.ThrowIfNull(candidates);
        var list = candidates.ToList();
        var groups = new List<AuthorGroup>();
        foreach (var g in list.Where(c => c.Orcid is not null).GroupBy(c => c.Orcid!, StringComparer.OrdinalIgnoreCase))
        {
            var members = g.OrderBy(m => m.Provider, StringComparer.Ordinal).ToList();
            groups.Add(new AuthorGroup("orcid:" + g.Key, members[0].Name, g.Key, members));
        }
        groups.AddRange(list.Where(c => c.Orcid is null).Select(c => new AuthorGroup($"{c.Provider}:{c.AuthorId}", c.Name, null, [c])));
        return groups.OrderByDescending(g => g.Members.Max(m => m.WorksCount ?? 0)).ThenBy(g => g.Name, StringComparer.Ordinal).ToList();
    }

    /// <summary>Gabung karya dari beberapa sumber per DOI (judul+tahun bila tanpa DOI); sitasi tetap per sumber.</summary>
    public static IReadOnlyList<(PublicationDto First, IReadOnlyList<CitationCountDto> Counts, IReadOnlyList<PublicationDto> All)> MergeWorks(
        IEnumerable<PublicationDto> works)
    {
        ArgumentNullException.ThrowIfNull(works);
        return works
            .GroupBy(w => LibraryService.NormalizeDoi(w.Identifiers.Doi) ?? $"t:{LibraryService.NormalizeTitle(w.Title)}|{w.Year}")
            .Select(g =>
            {
                var all = g.ToList();
                IReadOnlyList<CitationCountDto> counts = all.Select(w => w.CitationCount).OfType<CitationCountDto>()
                    .GroupBy(c => c.Provider).Select(x => x.First()).OrderBy(c => c.Provider, StringComparer.Ordinal).ToList();
                return (all[0], counts, (IReadOnlyList<PublicationDto>)all);
            })
            .OrderByDescending(x => x.Item2.Select(c => c.Count).DefaultIfEmpty(0).Max())
            .ToList();
    }
}
