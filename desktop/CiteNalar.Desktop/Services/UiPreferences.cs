namespace CiteNalar.Desktop.Services;

/// <summary>Preferensi tampilan yang diingat antarsesi (MAUI Preferences; bukan data rahasia).</summary>
public sealed class UiPreferences
{
    private const string SidebarKey = "ui.sidebar.collapsed";
    private const string ThemeKey = "ui.theme";

    public enum ThemeMode { System, Light, Dark }

    /// <summary>Dipicu saat tema atau sidebar diubah dari mana pun (header, palette, halaman Pengaturan).</summary>
    public event Action? Changed;

    public bool SidebarCollapsed
    {
        get => Preferences.Default.Get(SidebarKey, false);
        set { Preferences.Default.Set(SidebarKey, value); Changed?.Invoke(); }
    }

    public ThemeMode Theme
    {
        get => Enum.TryParse<ThemeMode>(Preferences.Default.Get(ThemeKey, nameof(ThemeMode.System)), out var m) ? m : ThemeMode.System;
        set { Preferences.Default.Set(ThemeKey, value.ToString()); Changed?.Invoke(); }
    }

    /// <summary>Cek akreditasi SINTA di laman SINTA untuk jurnal Indonesia (bisa dimatikan; kuartil SJR tetap lokal).</summary>
    public bool SintaLookup
    {
        get => Preferences.Default.Get("rank.sinta", true);
        set { Preferences.Default.Set("rank.sinta", value); Changed?.Invoke(); }
    }

    /// <summary>Lebar panel (px) untuk tata letak tiga panel, per halaman dan per panel.</summary>
    public int PaneWidth(string key, int fallback) => Preferences.Default.Get($"ui.pane.{key}", fallback);

    public void SetPaneWidth(string key, int px) => Preferences.Default.Set($"ui.pane.{key}", px);
}
