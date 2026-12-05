using System.Globalization;
using System.IO.Compression;
using System.Net;
using System.Security;
using System.Text;

namespace CiteNalar.Application.Reports;

/// <summary>HTML mandiri yang siap dicetak (Cetak → Simpan sebagai PDF di browser).</summary>
public static class HtmlReportRenderer
{
    private static readonly Dictionary<string, string> Colors = new(StringComparer.Ordinal)
    {
        ["supported"] = "#0F766E", ["unsupported"] = "#B45309", ["contradictory"] = "#B91C1C", ["invalid_metadata"] = "#C2410C",
        ["irrelevant_citation"] = "#4F46E5", ["suspected_fabricated"] = "#7E22CE", ["unverified"] = "#64748B",
        ["insufficient_evidence"] = "#475569", ["error"] = "#475569",
    };

    private static string E(string? s) => WebUtility.HtmlEncode(s ?? "");

    public static string Render(ReportModel m)
    {
        ArgumentNullException.ThrowIfNull(m);
        var L = m.Options.Lang;
        string T(string id, string en) => ReportText.T(L, id, en);
        var c = CultureInfo.InvariantCulture;
        var sb = new StringBuilder();
        sb.Append(CultureInfo.InvariantCulture, $"<!doctype html><html lang=\"{L}\"><head><meta charset=\"utf-8\"><title>{E(ReportText.Title(m))}</title><style>")
          .Append("body{font:14px/1.6 Inter,Segoe UI,system-ui,sans-serif;color:#0F172A;max-width:860px;margin:32px auto;padding:0 24px}")
          .Append("h1{font-size:24px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 8px;border-bottom:1px solid #E2E8F0;padding-bottom:4px}")
          .Append(".meta{color:#64748B;margin:0}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid #E2E8F0;vertical-align:top}")
          .Append("th{color:#475569;font-weight:600}.r{text-align:right}.st{font-weight:600;white-space:nowrap}.bar{display:flex;height:12px;border-radius:6px;overflow:hidden;margin:8px 0}")
          .Append(".ev{margin:4px 0 0;padding:6px 10px;border-left:3px solid #CBD5E1;background:#F8FAFC;font-size:12px}.sm{font-size:12px;color:#64748B}")
          .Append("@media print{body{margin:0;max-width:none}h2{break-after:avoid}tr{break-inside:avoid}}</style></head><body>");
        sb.Append(CultureInfo.InvariantCulture, $"<h1>{E(ReportText.Title(m))}</h1><p class=\"meta\">{E(T("Dibuat", "Generated"))} {E(ReportText.Date(m.GeneratedAt, L))} · {m.Documents.Count} {E(T("dokumen", "document(s)"))} · {m.Total} {E(T("sitasi", "citations"))} · CiteNalar</p>");

        var n = 1;
        if (m.Options.Summary)
        {
            sb.Append(CultureInfo.InvariantCulture, $"<h2>{n++}. {E(T("Ringkasan", "Summary"))}</h2><p>{E(ReportText.Summary(m))}</p><table><thead><tr><th>{E(T("Dokumen", "Document"))}</th><th>{E(T("Diverifikasi", "Verified"))}</th><th>{E(T("Metode", "Method"))}</th><th class=\"r\">{E(T("Sitasi", "Citations"))}</th></tr></thead><tbody>");
            foreach (var d in m.Documents)
            {
                sb.Append(CultureInfo.InvariantCulture, $"<tr><td>{E(d.Name)}</td><td>{E(ReportText.Date(d.VerifiedAt.ToLocalTime(), L))}</td><td>{E(d.Method)}</td><td class=\"r\">{d.Citations}</td></tr>");
            }
            sb.Append("</tbody></table>");
        }
        if (m.Options.Distribution)
        {
            sb.Append(CultureInfo.InvariantCulture, $"<h2>{n++}. {E(T("Distribusi status", "Status distribution"))}</h2><div class=\"bar\">");
            foreach (var s in ReportText.Order.Where(s => m.Counts.GetValueOrDefault(s) > 0))
            {
                sb.Append(CultureInfo.InvariantCulture, $"<span style=\"flex-grow:{m.Counts[s]};background:{(s == "insufficient_evidence" ? "#94A3B8" : Colors[s])}\"></span>");
            }
            sb.Append("</div><table><tbody>");
            foreach (var s in ReportText.Order.Where(s => s != "error" || m.Counts.ContainsKey(s)))
            {
                var k = m.Counts.GetValueOrDefault(s);
                var pct = m.Total == 0 ? "" : (100.0 * k / m.Total).ToString("0", c) + "%";
                sb.Append(CultureInfo.InvariantCulture, $"<tr><td class=\"st\" style=\"color:{Colors[s]}\">{E(ReportText.Status(s, L))}</td><td class=\"r\">{k}</td><td class=\"r sm\">{pct}</td></tr>");
            }
            sb.Append("</tbody></table>");
        }
        if (m.Options.NeedsReview)
        {
            var list = ReportText.ReviewList(m).ToList();
            sb.Append(CultureInfo.InvariantCulture, $"<h2>{n++}. {E(T("Sitasi yang perlu ditinjau", "Citations needing review"))} ({list.Count})</h2>");
            if (list.Count == 0) { sb.Append(CultureInfo.InvariantCulture, $"<p class=\"sm\">{E(T("Tidak ada.", "None."))}</p>"); }
            else
            {
                sb.Append(CultureInfo.InvariantCulture, $"<table><thead><tr><th>{E(T("Dokumen", "Document"))}</th><th>{E(T("Klaim", "Claim"))}</th><th>{E(T("Referensi", "Reference"))}</th><th>Status</th></tr></thead><tbody>");
                foreach (var x in list)
                {
                    sb.Append(CultureInfo.InvariantCulture, $"<tr><td>{E(x.Document)} <span class=\"sm\">{E(x.Marker)}</span></td><td>{E(x.Claim)}<div class=\"sm\">{E(x.Explanation)}</div></td><td>{E(x.Reference)}</td><td class=\"st\" style=\"color:{Colors.GetValueOrDefault(x.Status, "#475569")}\">{E(ReportText.Status(x.Status, L))}</td></tr>");
                }
                sb.Append("</tbody></table>");
            }
        }
        if (m.Options.Details)
        {
            sb.Append(CultureInfo.InvariantCulture, $"<h2>{n++}. {E(T("Detail per sitasi", "Per-citation details"))}</h2>");
            foreach (var x in m.Citations)
            {
                sb.Append(CultureInfo.InvariantCulture, $"<p><b>{E(x.Document)} {E(x.Marker)}</b> — <span class=\"st\" style=\"color:{Colors.GetValueOrDefault(x.Status, "#475569")}\">{E(ReportText.Status(x.Status, L))}</span><br>{E(x.Claim)}<br><span class=\"sm\">{E(x.Reference)}</span><br>{E(x.Explanation)}</p>");
                foreach (var ev in x.Evidence.Take(3))
                {
                    sb.Append(CultureInfo.InvariantCulture, $"<p class=\"ev\">#{ev.Rank} · {E(ev.Source)}<br>{E(ev.Text)}</p>");
                }
            }
        }
        if (m.Options.Methodology)
        {
            sb.Append(CultureInfo.InvariantCulture, $"<h2>{n++}. {E(T("Metodologi dan versi", "Methodology and versions"))}</h2><table><tbody>");
            sb.Append(CultureInfo.InvariantCulture, $"<tr><th>{E(T("Metode", "Method"))}</th><td>{E(string.Join(", ", m.Documents.Select(d => d.Method).Distinct()))}</td></tr>");
            sb.Append(CultureInfo.InvariantCulture, $"<tr><th>{E(T("Versi pipeline", "Pipeline version"))}</th><td>{E(string.Join(", ", m.Documents.Select(d => d.PipelineVersion).Distinct()))}</td></tr>");
            sb.Append(CultureInfo.InvariantCulture, $"<tr><th>Model</th><td>{(m.Models.Count == 0 ? "—" : E(string.Join(" · ", m.Models.Select(kv => $"{kv.Key}={kv.Value}"))))}</td></tr>");
            sb.Append(CultureInfo.InvariantCulture, $"<tr><th>{E(T("Profil ambang", "Threshold profile"))}</th><td>{E(string.Join(", ", m.ThresholdProfiles))}</td></tr></tbody></table>");
            sb.Append(CultureInfo.InvariantCulture, $"<p class=\"sm\">{E(T("Keyakinan adalah margin keputusan yang belum dikalibrasi, bukan probabilitas. Kemiripan semantik bukan bukti kebenaran. Tidak ditemukan di sumber tidak sama dengan fabrikasi.", "Confidence is an uncalibrated decision margin, not a probability. Semantic similarity is not evidence of truth. Not found in a source does not mean fabricated."))}</p>");
        }
        if (m.Options.ProviderLog)
        {
            sb.Append(CultureInfo.InvariantCulture, $"<h2>{n}. {E(T("Lampiran: sumber yang ditanya", "Appendix: sources queried"))}</h2><table><thead><tr><th>{E(T("Sitasi", "Citation"))}</th><th>{E(T("Sumber", "Source"))}</th><th>{E(T("Operasi", "Operation"))}</th><th>{E(T("Hasil", "Outcome"))}</th></tr></thead><tbody>");
            foreach (var x in m.Citations)
            {
                foreach (var a in x.Attempts)
                {
                    sb.Append(CultureInfo.InvariantCulture, $"<tr><td>{E(x.Document)} {E(x.Marker)}</td><td>{E(a.Provider)}</td><td>{E(a.Operation)}</td><td>{E(a.Outcome)}</td></tr>");
                }
            }
            sb.Append("</tbody></table>");
        }
        sb.Append("</body></html>");
        return sb.ToString();
    }
}

/// <summary>CSV satu baris per sitasi (UTF-8 dengan BOM agar Excel membaca karakter non-ASCII).</summary>
public static class CsvReportRenderer
{
    private static string Q(string? s) => "\"" + (s ?? "").Replace("\"", "\"\"", StringComparison.Ordinal) + "\"";

    public static byte[] Render(ReportModel m)
    {
        ArgumentNullException.ThrowIfNull(m);
        var sb = new StringBuilder("document,marker,claim,reference,status,status_label,confidence,calibrated,explanation\r\n");
        foreach (var x in m.Citations)
        {
            sb.Append(string.Join(',', Q(x.Document), Q(x.Marker), Q(x.Claim), Q(x.Reference), Q(x.Status),
                Q(ReportText.Status(x.Status, m.Options.Lang)), x.Confidence?.ToString("0.###", CultureInfo.InvariantCulture) ?? "",
                x.Calibrated ? "true" : "false", Q(x.Explanation))).Append("\r\n");
        }
        return [.. Encoding.UTF8.GetPreamble(), .. Encoding.UTF8.GetBytes(sb.ToString())];
    }
}

/// <summary>DOCX minimal (WordprocessingML) tanpa pustaka luar: judul, paragraf, dan tabel.</summary>
public static class DocxReportRenderer
{
    private static string X(string? s) => SecurityElement.Escape(s ?? "") ?? "";

    private static string P(string text, bool bold = false, int halfPoints = 22, string? color = null) =>
        $"<w:p><w:r><w:rPr>{(bold ? "<w:b/>" : "")}{(color is null ? "" : $"<w:color w:val=\"{color}\"/>")}<w:sz w:val=\"{halfPoints}\"/></w:rPr><w:t xml:space=\"preserve\">{X(text)}</w:t></w:r></w:p>";

    private static string Table(IEnumerable<string[]> rows, bool header = true)
    {
        var sb = new StringBuilder("<w:tbl><w:tblPr><w:tblW w:w=\"5000\" w:type=\"pct\"/><w:tblBorders>");
        foreach (var side in new[] { "top", "bottom", "insideH" }) { sb.Append(CultureInfo.InvariantCulture, $"<w:{side} w:val=\"single\" w:sz=\"4\" w:color=\"CBD5E1\"/>"); }
        sb.Append("</w:tblBorders></w:tblPr>");
        var first = header;
        foreach (var r in rows)
        {
            sb.Append("<w:tr>");
            foreach (var cell in r) { sb.Append("<w:tc>").Append(P(cell, first, 18)).Append("</w:tc>"); }
            sb.Append("</w:tr>");
            first = false;
        }
        return sb.Append("</w:tbl>").ToString();
    }

    public static byte[] Render(ReportModel m)
    {
        ArgumentNullException.ThrowIfNull(m);
        var L = m.Options.Lang;
        string T(string id, string en) => ReportText.T(L, id, en);
        var body = new StringBuilder();
        body.Append(P(ReportText.Title(m), true, 36));
        body.Append(P($"{T("Dibuat", "Generated")} {ReportText.Date(m.GeneratedAt, L)} · {m.Documents.Count} {T("dokumen", "document(s)")} · {m.Total} {T("sitasi", "citations")} · CiteNalar", false, 18, "64748B"));
        var n = 1;
        if (m.Options.Summary)
        {
            body.Append(P($"{n++}. {T("Ringkasan", "Summary")}", true, 28)).Append(P(ReportText.Summary(m)));
            body.Append(Table(new[] { new[] { T("Dokumen", "Document"), T("Diverifikasi", "Verified"), T("Metode", "Method"), T("Sitasi", "Citations") } }
                .Concat(m.Documents.Select(d => new[] { d.Name, ReportText.Date(d.VerifiedAt.ToLocalTime(), L), d.Method, d.Citations.ToString(CultureInfo.InvariantCulture) }))));
        }
        if (m.Options.Distribution)
        {
            body.Append(P($"{n++}. {T("Distribusi status", "Status distribution")}", true, 28));
            body.Append(Table(new[] { new[] { "Status", T("Jumlah", "Count") } }
                .Concat(ReportText.Order.Where(s => s != "error" || m.Counts.ContainsKey(s))
                    .Select(s => new[] { ReportText.Status(s, L), m.Counts.GetValueOrDefault(s).ToString(CultureInfo.InvariantCulture) }))));
        }
        if (m.Options.NeedsReview)
        {
            var list = ReportText.ReviewList(m).ToList();
            body.Append(P($"{n++}. {T("Sitasi yang perlu ditinjau", "Citations needing review")} ({list.Count})", true, 28));
            if (list.Count > 0)
            {
                body.Append(Table(new[] { new[] { T("Dokumen", "Document"), T("Klaim", "Claim"), T("Referensi", "Reference"), "Status" } }
                    .Concat(list.Select(x => new[] { $"{x.Document} {x.Marker}", x.Claim, x.Reference ?? "", ReportText.Status(x.Status, L) }))));
            }
        }
        if (m.Options.Details)
        {
            body.Append(P($"{n++}. {T("Detail per sitasi", "Per-citation details")}", true, 28));
            foreach (var x in m.Citations)
            {
                body.Append(P($"{x.Document} {x.Marker} — {ReportText.Status(x.Status, L)}", true, 20)).Append(P(x.Claim)).Append(P(x.Reference ?? "", false, 18, "64748B")).Append(P(x.Explanation));
                foreach (var ev in x.Evidence.Take(3)) { body.Append(P($"#{ev.Rank} · {ev.Source}: {ev.Text}", false, 18, "475569")); }
            }
        }
        if (m.Options.Methodology)
        {
            body.Append(P($"{n++}. {T("Metodologi dan versi", "Methodology and versions")}", true, 28));
            body.Append(Table(new[]
            {
                new[] { T("Metode", "Method"), string.Join(", ", m.Documents.Select(d => d.Method).Distinct()) },
                new[] { T("Versi pipeline", "Pipeline version"), string.Join(", ", m.Documents.Select(d => d.PipelineVersion).Distinct()) },
                new[] { "Model", m.Models.Count == 0 ? "—" : string.Join(" · ", m.Models.Select(kv => $"{kv.Key}={kv.Value}")) },
                new[] { T("Profil ambang", "Threshold profile"), string.Join(", ", m.ThresholdProfiles) },
            }, header: false));
            body.Append(P(T("Keyakinan adalah margin keputusan yang belum dikalibrasi, bukan probabilitas. Kemiripan semantik bukan bukti kebenaran. Tidak ditemukan di sumber tidak sama dengan fabrikasi.",
                "Confidence is an uncalibrated decision margin, not a probability. Semantic similarity is not evidence of truth. Not found in a source does not mean fabricated."), false, 18, "64748B"));
        }
        if (m.Options.ProviderLog)
        {
            body.Append(P($"{n}. {T("Lampiran: sumber yang ditanya", "Appendix: sources queried")}", true, 28));
            body.Append(Table(new[] { new[] { T("Sitasi", "Citation"), T("Sumber", "Source"), T("Operasi", "Operation"), T("Hasil", "Outcome") } }
                .Concat(m.Citations.SelectMany(x => x.Attempts.Select(a => new[] { $"{x.Document} {x.Marker}", a.Provider, a.Operation, a.Outcome })))));
        }

        var document = "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\"><w:body>"
            + body + "<w:sectPr><w:pgSz w:w=\"11906\" w:h=\"16838\"/><w:pgMar w:top=\"1134\" w:right=\"1134\" w:bottom=\"1134\" w:left=\"1134\"/></w:sectPr></w:body></w:document>";
        using var ms = new MemoryStream();
        using (var zip = new ZipArchive(ms, ZipArchiveMode.Create, leaveOpen: true))
        {
            void Add(string path, string content)
            {
                using var w = new StreamWriter(zip.CreateEntry(path, CompressionLevel.Optimal).Open(), new UTF8Encoding(false));
                w.Write(content);
            }
            Add("[Content_Types].xml", "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\"><Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/><Default Extension=\"xml\" ContentType=\"application/xml\"/><Override PartName=\"/word/document.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"/></Types>");
            Add("_rels/.rels", "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"word/document.xml\"/></Relationships>");
            Add("word/document.xml", document);
        }
        return ms.ToArray();
    }
}
