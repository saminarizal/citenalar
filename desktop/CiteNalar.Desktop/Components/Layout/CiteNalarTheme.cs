using MudBlazor;

namespace CiteNalar.Desktop.Components.Layout;

/// <summary>
/// Tema MudBlazor dari design tokens (docs/10, docs/27 §4). Nilai warna dibuat oleh
/// design-system/build-tokens.mjs ke <see cref="DesignTokens"/>; jangan tulis heksadesimal di sini.
/// Isi tombol primer memakai teal-700 (bukan teal-600) agar teks putih lolos kontras AA.
/// </summary>
public static class CiteNalarTheme
{
    private static readonly string[] Body = ["Inter", "system-ui", "-apple-system", "Segoe UI", "sans-serif"];
    private static readonly string[] Display = ["Plus Jakarta Sans", "Inter", "system-ui", "sans-serif"];

    public static MudTheme Theme { get; } = new()
    {
        PaletteLight = new PaletteLight
        {
            Primary = DesignTokens.LightPrimaryStrong,
            PrimaryContrastText = "#FFFFFF",
            Secondary = DesignTokens.ColorSlate600,
            Tertiary = DesignTokens.ColorTeal500,
            Info = DesignTokens.StatusIrrelevant,
            Success = DesignTokens.StatusSupportedLight,
            Warning = DesignTokens.StatusUnsupported,
            Error = DesignTokens.StatusContradictory,
            Background = DesignTokens.LightBg,
            BackgroundGray = DesignTokens.LightElevated,
            Surface = DesignTokens.LightSurface,
            AppbarBackground = DesignTokens.LightSurface,
            AppbarText = DesignTokens.LightText,
            DrawerBackground = DesignTokens.LightSurface,
            DrawerText = DesignTokens.LightText,
            DrawerIcon = DesignTokens.LightText2,
            TextPrimary = DesignTokens.LightText,
            TextSecondary = DesignTokens.LightText2,
            ActionDefault = DesignTokens.LightText2,
            LinesDefault = DesignTokens.LightBorder,
            LinesInputs = "#CBD5E1",
            TableLines = DesignTokens.LightBorder,
            Divider = DesignTokens.LightBorder,
            DividerLight = DesignTokens.LightElevated,
        },
        PaletteDark = new PaletteDark
        {
            Primary = DesignTokens.DarkPrimary,
            PrimaryContrastText = DesignTokens.DarkBg,
            Secondary = DesignTokens.DarkText2,
            Tertiary = DesignTokens.ColorTeal500,
            Info = DesignTokens.StatusDarkIrrelevant,
            Success = DesignTokens.StatusSupportedDark,
            Warning = DesignTokens.StatusDarkUnsupported,
            Error = DesignTokens.StatusDarkContradictory,
            Background = DesignTokens.DarkBg,
            BackgroundGray = DesignTokens.DarkElevated,
            Surface = DesignTokens.DarkSurface,
            AppbarBackground = DesignTokens.DarkSurface,
            AppbarText = DesignTokens.DarkText,
            DrawerBackground = DesignTokens.DarkSurface,
            DrawerText = DesignTokens.DarkText,
            DrawerIcon = DesignTokens.DarkText2,
            TextPrimary = DesignTokens.DarkText,
            TextSecondary = DesignTokens.DarkText2,
            ActionDefault = DesignTokens.DarkText2,
            LinesDefault = DesignTokens.DarkBorder,
            LinesInputs = "#475569",
            TableLines = DesignTokens.DarkBorder,
            Divider = DesignTokens.DarkBorder,
            DividerLight = DesignTokens.DarkElevated,
        },
        Typography = new Typography
        {
            Default = new DefaultTypography { FontFamily = Body, FontSize = "0.875rem", LineHeight = "1.5", LetterSpacing = "normal" },
            H4 = new H4Typography { FontFamily = Display, FontSize = "1.75rem", FontWeight = "700", LineHeight = "1.25", LetterSpacing = "-0.01em" },
            H5 = new H5Typography { FontFamily = Display, FontSize = "1.25rem", FontWeight = "700", LineHeight = "1.3", LetterSpacing = "normal" },
            H6 = new H6Typography { FontFamily = Display, FontSize = "1rem", FontWeight = "700", LineHeight = "1.4", LetterSpacing = "normal" },
            Subtitle1 = new Subtitle1Typography { FontFamily = Body, FontSize = "0.9375rem", FontWeight = "600", LineHeight = "1.4" },
            Subtitle2 = new Subtitle2Typography { FontFamily = Body, FontSize = "0.8125rem", FontWeight = "600", LineHeight = "1.4" },
            Body1 = new Body1Typography { FontFamily = Body, FontSize = "0.875rem", LineHeight = "1.55" },
            Body2 = new Body2Typography { FontFamily = Body, FontSize = "0.8125rem", LineHeight = "1.5" },
            Caption = new CaptionTypography { FontFamily = Body, FontSize = "0.75rem", LineHeight = "1.4", LetterSpacing = "normal" },
            Button = new ButtonTypography { FontFamily = Body, FontSize = "0.8125rem", FontWeight = "600", TextTransform = "none", LetterSpacing = "normal" },
            Overline = new OverlineTypography { FontFamily = Body, FontSize = "0.75rem", FontWeight = "600", TextTransform = "none", LetterSpacing = "normal" },
        },
        LayoutProperties = new LayoutProperties
        {
            DefaultBorderRadius = "8px",
            AppbarHeight = "56px",
            DrawerWidthLeft = "248px",
            DrawerMiniWidthLeft = "64px",
        },
    };
}
