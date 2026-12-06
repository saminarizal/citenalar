using System.Globalization;

namespace CiteNalar.Application.Recommendation;

/// <summary>Teks progres untuk halaman Rekomendasi sitasi.</summary>
public static class RecommendProgress
{
    /// <summary>
    /// Rentang kandidat yang sedang dinilai dan lama kelompok itu berjalan, mis.
    /// "Menilai kandidat 6–10 dari 15, berjalan 0:42. 5 sudah dinilai dan tampil di bawah."
    /// Engine menilai per kelompok, jadi hitungan selesai hanya naik saat satu kelompok rampung.
    /// </summary>
    public static string AssessingText(int assessed, int toAssess, int batch, TimeSpan batchElapsed)
    {
        if (toAssess <= 0) { return "Menyiapkan penilaian…"; }
        if (assessed >= toAssess) { return $"{toAssess} dari {toAssess} kandidat dinilai. Menyusun hasil…"; }
        var from = Math.Max(assessed, 0) + 1;
        var to = Math.Min(from - 1 + Math.Max(batch, 1), toAssess);
        var range = from == to ? $"kandidat {from}" : $"kandidat {from}–{to}";
        var done = assessed > 0 ? $" {assessed} sudah dinilai dan tampil di bawah." : "";
        return $"Menilai {range} dari {toAssess}, berjalan {Clock(batchElapsed)}.{done}";
    }

    /// <summary>Ringkasan singkat untuk bilah status, mis. "menilai 5/15 · 1:20" atau "mencari · 0:12".</summary>
    public static string StatusBarText(string stage, int assessed, int toAssess, TimeSpan elapsed) => stage switch
    {
        "assessing" when toAssess > 0 => $"menilai {Math.Clamp(assessed, 0, toAssess)}/{toAssess} · {Clock(elapsed)}",
        "loading_models" => $"memuat model · {Clock(elapsed)}",
        "searching" => $"mencari · {Clock(elapsed)}",
        _ => Clock(elapsed),
    };

    /// <summary>Durasi sebagai m:ss, atau h:mm:ss setelah satu jam.</summary>
    public static string Clock(TimeSpan t)
    {
        if (t < TimeSpan.Zero) { t = TimeSpan.Zero; }
        return t.TotalHours >= 1
            ? t.ToString(@"h\:mm\:ss", CultureInfo.InvariantCulture)
            : $"{(int)t.TotalMinutes}:{t.Seconds:00}";
    }
}
