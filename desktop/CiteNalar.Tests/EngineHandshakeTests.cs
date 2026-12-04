using CiteNalar.Shared.Engine;

namespace CiteNalar.Tests;

public class EngineHandshakeTests
{
    private static readonly string ValidToken = new('a', 43);

    [Fact]
    public void Parse_valid_line()
    {
        var hs = EngineHandshake.Parse($$"""{"citenalar_engine":"ready","port":53127,"token":"{{ValidToken}}","version":"0.1.0","api":"v1"}""");
        Assert.Equal(53127, hs.Port);
        Assert.Equal(new Uri("http://127.0.0.1:53127/"), hs.BaseAddress);
        Assert.Equal("0.1.0", hs.Version);
    }

    [Theory]
    [InlineData(null)]
    [InlineData("")]
    [InlineData("INFO: Started server process")]
    [InlineData("""{"citenalar_engine":"starting","port":53127,"token":"x","api":"v1"}""")]
    [InlineData("""{"citenalar_engine":"ready","port":80,"token":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","api":"v1"}""")]
    [InlineData("""{"citenalar_engine":"ready","port":53127,"token":"short","api":"v1"}""")]
    [InlineData("""{"citenalar_engine":"ready","port":53127,"token":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","api":"v2"}""")]
    public void Parse_rejects_invalid(string? line)
    {
        Assert.Throws<FormatException>(() => EngineHandshake.Parse(line));
    }

    [Fact]
    public void ToString_never_reveals_token()
    {
        var hs = new EngineHandshake(50000, ValidToken, "0.1.0", "v1");
        Assert.DoesNotContain(ValidToken, hs.ToString(), StringComparison.Ordinal);
    }
}
