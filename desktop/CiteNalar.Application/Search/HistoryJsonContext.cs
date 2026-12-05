using System.Text.Json;
using System.Text.Json.Serialization;

namespace CiteNalar.Application.Search;

[JsonSourceGenerationOptions(
    PropertyNamingPolicy = JsonKnownNamingPolicy.SnakeCaseLower,
    DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull)]
[JsonSerializable(typeof(List<string>))]
[JsonSerializable(typeof(Dictionary<string, JsonElement?>))]
[JsonSerializable(typeof(List<ProviderRunSummary>))]
internal sealed partial class HistoryJsonContext : JsonSerializerContext
{
}
