namespace CiteNalar.Domain.Providers;

/// <summary>Status akses aktual provider (docs/05 §4). Terpisah dari kategori referensi PoP.</summary>
public enum ProviderStatus
{
    Available,
    Connected,
    NotConfigured,
    AuthenticationRequired,
    RateLimited,
    SubscriptionRequired,
    Unavailable,
    ManualImportOnly,
}

/// <summary>Kategori referensi ala Publish or Perish — label informasi, bukan jaminan akses.</summary>
public enum ProviderReferenceCategory
{
    /// <summary>A — Free.</summary>
    Free,
    /// <summary>B — Free registration required.</summary>
    FreeRegistration,
    /// <summary>C — External subscription.</summary>
    Subscription,
    /// <summary>D — External data import.</summary>
    ExternalImport,
}
