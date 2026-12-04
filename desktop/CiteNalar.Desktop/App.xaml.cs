using CiteNalar.Application.Engine;

namespace CiteNalar.Desktop;

public partial class App : Microsoft.Maui.Controls.Application
{
    private readonly IEngineHost _engine;

    public App(IEngineHost engine)
    {
        _engine = engine;
        InitializeComponent();
    }

    protected override Window CreateWindow(IActivationState? activationState)
    {
        var window = new Window(new MainPage()) { Title = "CiteNalar", MinimumWidth = 1024, MinimumHeight = 680 };
        // Hentikan engine dengan rapi saat jendela ditutup; watchdog parent-PID di engine
        // menjadi jaring pengaman bila aplikasi berhenti mendadak.
        window.Destroying += async (_, _) => await _engine.StopAsync().ConfigureAwait(false);
        return window;
    }
}
