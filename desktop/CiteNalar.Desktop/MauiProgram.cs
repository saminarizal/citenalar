using CiteNalar.Application.Dashboard;
using CiteNalar.Application.Engine;
using CiteNalar.Application.Providers;
using CiteNalar.Application.Search;
using CiteNalar.Application.Verification;
using CiteNalar.Application.Workspace;
using CiteNalar.Desktop.Services;
using CiteNalar.Infrastructure.Engine;
using CiteNalar.Infrastructure.Persistence;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Logging;
using MudBlazor.Services;

namespace CiteNalar.Desktop;

public static class MauiProgram
{
    public static MauiApp CreateMauiApp()
    {
        var builder = MauiApp.CreateBuilder();
        builder
            .UseMauiApp<App>();

        builder.Services.AddMauiBlazorWebView();
        builder.Services.AddMudServices();

#if DEBUG
        builder.Services.AddBlazorWebViewDeveloperTools();
        builder.Logging.AddDebug();
#endif

        var dataDir = AppPaths.DataDirectory;
        Directory.CreateDirectory(dataDir);

        builder.Services.AddDbContextFactory<AppDbContext>(o =>
            o.UseSqlite($"Data Source={Path.Combine(dataDir, "app.db")}"));

        builder.Services.AddSingleton<ISecretStore, MauiSecretStore>();
        builder.Services.AddSingleton<IEngineHost>(sp => new EngineProcessManager(
            () => EngineLaunchConfiguration.Resolve(dataDir),
            sp.GetRequiredService<ILogger<EngineProcessManager>>()));
        builder.Services.AddSingleton<IEngineClient, EngineHttpClient>();
        builder.Services.AddSingleton<IProviderClient, EngineProviderClient>();
        builder.Services.AddSingleton<ProviderCredentialService>();
        builder.Services.AddSingleton<EngineCoordinator>();
        builder.Services.AddSingleton<ISearchClient, EngineSearchClient>();
        builder.Services.AddSingleton<ISearchHistoryStore, SqliteSearchHistoryStore>();
        builder.Services.AddSingleton<SearchHistoryService>();
        builder.Services.AddSingleton<IVerificationClient, EngineVerificationClient>();
        builder.Services.AddSingleton<CiteNalar.Application.Zotero.IZoteroClient, EngineZoteroClient>();
        builder.Services.AddSingleton<CiteNalar.Application.Zotero.ZoteroService>();
        builder.Services.AddSingleton<CiteNalar.Application.Llm.ILlmClient, EngineLlmClient>();
        builder.Services.AddSingleton<IWorkspaceStore, SqliteWorkspaceStore>();
        builder.Services.AddSingleton<CiteNalar.Application.Library.ILibraryStore, SqliteLibraryStore>();
        builder.Services.AddSingleton<CiteNalar.Application.Library.LibraryService>();
        builder.Services.AddSingleton<IDocumentStorage>(_ => new FileDocumentStorage(AppPaths.EngineDataDirectory));
        builder.Services.AddSingleton<WorkspaceService>();
        builder.Services.AddSingleton<VerificationService>();
        builder.Services.AddSingleton<DashboardService>();
        builder.Services.AddSingleton<CiteNalar.Application.Analytics.CitationAnalyticsService>();
        builder.Services.AddSingleton<CiteNalar.Application.Reports.ProjectReportService>();
        builder.Services.AddSingleton<CiteNalar.Application.Reports.ManuscriptExportService>();
        builder.Services.AddSingleton<UiPreferences>();
        builder.Services.AddSingleton<JournalRankService>();
        builder.Services.AddSingleton<NotificationCenter>();
        builder.Services.AddSingleton<EngineMonitor>();
        builder.Services.AddSingleton<AiComponentService>();
        builder.Services.AddSingleton<VerificationJobTracker>();
        builder.Services.AddSingleton<RecommendationTracker>();

        return builder.Build();
    }
}
