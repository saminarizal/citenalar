using MudBlazor;

namespace CiteNalar.Desktop.Components.Layout;

/// <summary>
/// Tema MudBlazor dari design tokens (docs/10). Nilai warna dibuat oleh
/// design-system/build-tokens.mjs ke <see cref="DesignTokens"/>; jangan ubah manual.
/// </summary>
public static class CiteNalarTheme
{
    public static MudTheme Theme { get; } = new()
    {
        PaletteLight = new PaletteLight
        {
            Primary = DesignTokens.ColorTeal600,
            Secondary = DesignTokens.ColorSlate500,
            AppbarBackground = DesignTokens.ColorNavy900,
            AppbarText = DesignTokens.ColorWhite50,
            Background = DesignTokens.ColorWhite50,
            TextPrimary = DesignTokens.ColorNavy900,
            Success = DesignTokens.StatusSupportedLight,
            Error = DesignTokens.StatusContradictory,
            Warning = DesignTokens.StatusUnsupported,
        },
        PaletteDark = new PaletteDark
        {
            Primary = DesignTokens.ColorTeal400,
            Secondary = DesignTokens.ColorSlate500,
            AppbarBackground = DesignTokens.ColorNavy900,
            Background = DesignTokens.ColorNavy900,
            Surface = "#11233B",
            TextPrimary = DesignTokens.ColorWhite50,
            Success = DesignTokens.StatusSupportedDark,
            Error = DesignTokens.StatusContradictory,
            Warning = DesignTokens.StatusUnsupported,
        },
        Typography = new Typography
        {
            Default = new DefaultTypography
            {
                FontFamily = ["Inter", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
            },
            H4 = new H4Typography { FontFamily = ["Plus Jakarta Sans", "Inter", "sans-serif"], FontWeight = "600" },
            H6 = new H6Typography { FontFamily = ["Plus Jakarta Sans", "Inter", "sans-serif"], FontWeight = "600" },
        },
        LayoutProperties = new LayoutProperties { DefaultBorderRadius = "8px" },
    };
}
