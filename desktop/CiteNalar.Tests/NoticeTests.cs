using System.Text.Json;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Tests;

public sealed class NoticeTests
{
    private const string Base =
        "\"cluster_id\":\"k\",\"title\":\"T\",\"authors\":[],\"issn\":[],\"abstract_available\":false," +
        "\"identifiers\":{\"doi\":\"10.1021/am300292v\"},\"citation_counts\":[],\"sources\":[\"openalex\"],\"members\":[]," +
        "\"field_provenance\":{},\"metadata_status\":\"single_source\",\"conflicts\":[],\"possible_duplicates\":[],\"access_notes\":[]";

    private static UnifiedRecordDto Parse(string extra) =>
        JsonSerializer.Deserialize("{" + Base + extra + "}", SearchJsonContext.Default.UnifiedRecordDto)!;

    [Fact]
    public void Retraction_notice_is_read_from_engine_json()
    {
        var r = Parse(",\"notices_checked\":true,\"notices\":[{\"type\":\"retraction\",\"label\":\"Retraction\"," +
                      "\"notice_doi\":\"10.1021/acsami.9b11759\",\"date\":\"2019-07-26\",\"source\":\"retraction-watch\",\"provider\":\"crossref\"}," +
                      "{\"type\":\"correction\",\"notice_doi\":\"10.5555/c\",\"source\":\"publisher\",\"provider\":\"crossref\"}]");
        Assert.True(r.NoticesChecked);
        Assert.True(r.IsRetracted);
        Assert.Equal(2, r.NoticeList.Count);
        Assert.Equal("10.1021/acsami.9b11759", r.NoticeList[0].NoticeDoi);
        Assert.False(r.NoticeList[1].IsRetraction);
    }

    [Fact]
    public void Older_records_without_notices_still_load()
    {
        var r = Parse("");
        Assert.Empty(r.NoticeList);
        Assert.False(r.IsRetracted);
        Assert.False(r.NoticesChecked);
    }

    [Fact]
    public void Correction_alone_is_not_a_retraction()
    {
        var r = Parse(",\"notices\":[{\"type\":\"expression_of_concern\",\"provider\":\"crossref\"}]");
        Assert.False(r.IsRetracted);
        Assert.Single(r.NoticeList);
    }
}
